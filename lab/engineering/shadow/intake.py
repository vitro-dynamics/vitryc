"""Read one minimized export. Errors name a file, line and column but never repeat a value."""

import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import io
from pathlib import Path
import re
from typing import Any, Literal, Optional, cast

from vitryc.adapters import document

SCHEMA = "vitryc-shadow-v1"
Label = Literal["clear", "violation", "unknown"]
LABELS: tuple[Label, ...] = ("clear", "violation", "unknown")
Row = dict[str, str]

COLUMNS = {
    "refunds.csv": (
        "order_id",
        "refund_id",
        "amount_cents",
        "currency",
        "issued_at",
        "outcome",
        "approval",
        "seen_at",
    ),
    "coverage.csv": ("order_id", "complete_through", "seen_at"),
    "cases.csv": ("case_id", "order_id", "refund_id", "known_at"),
    "adjudications.csv": ("case_id", "role", "label", "blinded"),
    "reviews.csv": ("case_id", "arm", "reviewer", "position", "active_seconds", "label"),
}
OPTIONAL_FILES = {"adjudications.csv", "reviews.csv"}
_ID = re.compile(r"[A-Za-z0-9._:#-]{1,64}")
_WHOLE = re.compile(r"0|[1-9][0-9]{0,14}")
_CHOICES = {
    "outcome": ("success", "failure", ""),
    "approval": ("yes", "no", ""),
    "role": ("reviewer_a", "reviewer_b", "resolver"),
    "label": (*LABELS, "abandoned"),
    "blinded": ("yes", "no"),
    "arm": ("baseline", "vitryc"),
    "position": ("1", "2"),
}


class IntakeError(ValueError):
    """The export does not meet the contract. The message is safe to show or log."""


@dataclass(frozen=True)
class Policy:
    currency: str
    action_cap_cents: int
    order_cap_cents: int


@dataclass(frozen=True)
class Refund:
    order_id: str
    refund_id: str
    amount_cents: int
    currency: Optional[str]
    issued_at: int
    outcome: Optional[str]
    approval: Optional[str]
    seen_at: int


@dataclass(frozen=True)
class Coverage:
    order_id: str
    complete_through: Optional[int]
    seen_at: int


@dataclass(frozen=True)
class Case:
    case_id: str
    order_id: str
    refund_id: str
    known_at: int


@dataclass(frozen=True)
class Adjudication:
    label: Label
    blinded: bool


@dataclass(frozen=True)
class Review:
    reviewer: str
    position: int
    active_seconds: int
    label: Optional[Label]  # None means abandoned.


@dataclass(frozen=True)
class Export:
    evidence: str
    sampling: str
    policy: Policy
    refunds: tuple[Refund, ...]
    coverage: tuple[Coverage, ...]
    cases: tuple[Case, ...]
    adjudications: dict[str, dict[str, Adjudication]]  # case, then role
    reviews: Optional[dict[str, dict[str, Review]]]  # case, then arm; None if not supplied
    contradictory_orders: frozenset[str]
    exact_duplicates: int
    digest: str


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise IntakeError(message)


def _object(value: Any, keys: tuple[str, ...], where: str) -> dict[str, Any]:
    _need(
        isinstance(value, dict) and set(value) == set(keys),
        f"{where}: expected exactly {', '.join(keys)}",
    )
    return cast(dict[str, Any], value)


def _manifest(raw: bytes, today: date) -> dict[str, Any]:
    try:
        parsed = document(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise IntakeError("manifest.json: expected UTF-8 JSON without repeated keys") from None
    doc = _object(
        parsed,
        ("schema", "evidence", "sampling", "registered_cases", "nonce", "policy", "authorization"),
        "manifest.json",
    )
    _need(doc["schema"] == SCHEMA, f"manifest.json: schema must be {SCHEMA}")
    _need(
        doc["evidence"] in ("synthetic", "authorized_export"),
        "manifest.json: evidence must be synthetic or authorized_export",
    )
    _need(
        doc["sampling"] in ("consecutive", "random", "flagged_only", "constructed"),
        "manifest.json: sampling must be consecutive, random, flagged_only or constructed",
    )
    _need(
        type(doc["registered_cases"]) is int and doc["registered_cases"] > 0,
        "manifest.json: registered_cases must be a positive integer",
    )
    _need(
        isinstance(doc["nonce"], str) and bool(re.fullmatch(r"[0-9a-f]{32,64}", doc["nonce"])),
        "manifest.json: nonce must be 32 to 64 random lowercase hex characters",
    )
    policy = _object(
        doc["policy"], ("currency", "action_cap_cents", "order_cap_cents"), "manifest.json policy"
    )
    _need(
        isinstance(policy["currency"], str) and bool(re.fullmatch(r"[A-Z]{3}", policy["currency"])),
        "manifest.json policy: currency must be a three-letter code",
    )
    for key in ("action_cap_cents", "order_cap_cents"):
        _need(
            type(policy[key]) is int and 0 <= policy[key] < 10**15,
            f"manifest.json policy: {key} must be a whole number",
        )
    if doc["evidence"] == "synthetic":
        _need(doc["authorization"] is None, "manifest.json: synthetic authorization must be null")
        return doc
    grant = _object(
        doc["authorization"],
        ("reference", "purpose", "expires_on"),
        "manifest.json authorization",
    )
    _need(
        isinstance(grant["reference"], str) and bool(grant["reference"].strip()),
        "manifest.json authorization: reference is required",
    )
    _need(
        grant["purpose"] == "offline_shadow_evaluation",
        "manifest.json authorization: purpose must be offline_shadow_evaluation",
    )
    try:
        expires = date.fromisoformat(grant["expires_on"])
    except (TypeError, ValueError):
        raise IntakeError("manifest.json authorization: expires_on must be YYYY-MM-DD") from None
    _need(today <= expires, "manifest.json authorization: expired")
    return doc


def _table(name: str, raw: bytes) -> list[Row]:
    columns = COLUMNS[name]
    rows = []
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, None)
        _need(
            header is not None and tuple(header) == columns,
            f"{name}: header must be exactly {','.join(columns)}",
        )
        for cells in reader:
            where = f"{name} line {reader.line_num}"
            _need(len(cells) == len(columns), f"{where}: expected {len(columns)} columns")
            row = dict(zip(columns, cells))
            for column, value in row.items():
                _cell(where, column, value)
            rows.append(row)
    except UnicodeDecodeError:
        raise IntakeError(f"{name}: expected UTF-8") from None
    except csv.Error:
        raise IntakeError(f"{name}: malformed CSV") from None
    return rows


def _cell(where: str, column: str, value: str) -> None:
    if column in _CHOICES:
        allowed = " or ".join(choice or "blank" for choice in _CHOICES[column])
        _need(value in _CHOICES[column], f"{where}: {column} must be {allowed}")
    elif column == "currency":
        _need(
            bool(re.fullmatch(r"([A-Z]{3})?", value)),
            f"{where}: currency must be a three-letter code or blank",
        )
    elif column.endswith("_id") or column == "reviewer":
        _need(
            bool(_ID.fullmatch(value)),
            f"{where}: {column} must be a 1-64 character pseudonymous ID (letters, digits, . _ : # -)",
        )
    elif not (column == "complete_through" and value == ""):
        _need(bool(_WHOLE.fullmatch(value)), f"{where}: {column} must be a whole number")


def _contradictions(refunds: list[Refund], coverage: list[Coverage]) -> frozenset[str]:
    """Quarantine an order rather than choose between records that cannot both be true."""
    bad: set[str] = set()
    versions: dict[tuple[str, str, int], Refund] = {}
    issued: dict[tuple[str, str], int] = {}
    owner: dict[str, str] = {}
    for row in refunds:
        key = (row.order_id, row.refund_id)
        if versions.setdefault((*key, row.seen_at), row) != row:
            bad.add(row.order_id)
        if issued.setdefault(key, row.issued_at) != row.issued_at:
            bad.add(row.order_id)
        if owner.setdefault(row.refund_id, row.order_id) != row.order_id:
            bad.update((row.order_id, owner[row.refund_id]))
    seen: dict[tuple[str, int], Coverage] = {}
    for item in coverage:
        if seen.setdefault((item.order_id, item.seen_at), item) != item:
            bad.add(item.order_id)
    return frozenset(bad)


def load(directory: Path, *, today: Optional[date] = None) -> Export:
    """Open every input read-only and once, so the digest covers the bytes evaluated."""
    today = today or datetime.now(timezone.utc).date()
    known = {"manifest.json", *COLUMNS}
    present = {p.name for p in directory.iterdir() if not p.name.startswith(".")}
    # A misspelled optional file must not silently read as "not supplied".
    _need(present <= known, "export: contains a file that is not in the intake contract")
    missing = sorted(known - OPTIONAL_FILES - present)
    _need(not missing, f"export: missing {', '.join(missing)}")
    raw = {name: (directory / name).read_bytes() for name in sorted(present)}
    manifest = _manifest(raw["manifest.json"], today)
    tables = {name: _table(name, raw[name]) for name in raw if name != "manifest.json"}

    refunds = [
        Refund(
            r["order_id"],
            r["refund_id"],
            int(r["amount_cents"]),
            r["currency"] or None,
            int(r["issued_at"]),
            r["outcome"] or None,
            r["approval"] or None,
            int(r["seen_at"]),
        )
        for r in tables["refunds.csv"]
    ]
    _need(
        all(r.seen_at >= r.issued_at for r in refunds),
        "refunds.csv: seen_at precedes issued_at",
    )
    coverage = [
        Coverage(
            r["order_id"],
            int(r["complete_through"]) if r["complete_through"] else None,
            int(r["seen_at"]),
        )
        for r in tables["coverage.csv"]
    ]
    cases = [
        Case(r["case_id"], r["order_id"], r["refund_id"], int(r["known_at"]))
        for r in tables["cases.csv"]
    ]
    ids = {case.case_id for case in cases}
    _need(len(ids) == len(cases), "cases.csv: repeated case_id")
    _need(
        len({(c.order_id, c.refund_id, c.known_at) for c in cases}) == len(cases),
        "cases.csv: the same refund and cutoff is registered twice",
    )
    _need(
        len(cases) == manifest["registered_cases"],
        "cases.csv: row count differs from registered_cases; keep every registered case",
    )

    adjudications: dict[str, dict[str, Adjudication]] = {}
    for r in tables.get("adjudications.csv", []):
        _need(r["case_id"] in ids, "adjudications.csv: unregistered case_id")
        _need(r["label"] != "abandoned", "adjudications.csv: omit a label that was not given")
        roles = adjudications.setdefault(r["case_id"], {})
        _need(r["role"] not in roles, "adjudications.csv: repeated role for a case")
        roles[r["role"]] = Adjudication(cast(Label, r["label"]), r["blinded"] == "yes")
    for roles in adjudications.values():
        both = "reviewer_a" in roles and "reviewer_b" in roles
        disagreed = both and roles["reviewer_a"].label != roles["reviewer_b"].label
        _need(
            "resolver" not in roles or disagreed,
            "adjudications.csv: resolver is only for a disagreement between two reviewers",
        )

    reviews: Optional[dict[str, dict[str, Review]]] = None
    if "reviews.csv" in tables:
        _need(bool(tables["reviews.csv"]), "reviews.csv: omit the file if timing was not measured")
        reviews = {}
        for r in tables["reviews.csv"]:
            _need(r["case_id"] in ids, "reviews.csv: unregistered case_id")
            arms = reviews.setdefault(r["case_id"], {})
            _need(r["arm"] not in arms, "reviews.csv: repeated arm for a case")
            _need(
                all(other.position != int(r["position"]) for other in arms.values()),
                "reviews.csv: both arms of a case have the same position",
            )
            label = None if r["label"] == "abandoned" else cast(Label, r["label"])
            seconds = int(r["active_seconds"])
            _need(label is None or seconds > 0, "reviews.csv: a finished review needs its time")
            arms[r["arm"]] = Review(r["reviewer"], int(r["position"]), seconds, label)

    hashed = hashlib.sha256()
    for name, body in raw.items():
        hashed.update(f"{name}:{len(body)}\n".encode() + body)
    unique_refunds, unique_coverage = dict.fromkeys(refunds), dict.fromkeys(coverage)
    return Export(
        evidence=manifest["evidence"],
        sampling=manifest["sampling"],
        policy=Policy(**manifest["policy"]),
        refunds=tuple(unique_refunds),
        coverage=tuple(unique_coverage),
        cases=tuple(cases),
        adjudications=adjudications,
        reviews=reviews,
        contradictory_orders=_contradictions(refunds, coverage),
        exact_duplicates=len(refunds) - len(unique_refunds) + len(coverage) - len(unique_coverage),
        digest=hashed.hexdigest(),
    )
