"""Read one pilot export. Fails closed on layout; never repairs a merchant's records."""

from __future__ import annotations

import csv
from datetime import date, datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import stat
from typing import Any, NamedTuple

from vitryc.adapters import _id, _int, document

SCHEMA = "vitryc-pilot-v2"
FIELDS = {
    "refunds.csv": "order_id refund_id amount_cents currency issued_at outcome approval seen_at",
    "coverage.csv": "order_id complete_through seen_at",
    "cases.csv": "case_id order_id refund_id known_at stratum",
    "adjudications.csv": "case_id role label",
    "reviews.csv": "case_id arm reviewer sequence active_seconds label supported",
}
OPTIONAL = ("adjudications.csv", "reviews.csv")
LABELS = {"clear", "violation", "unknown"}
ROLES = {"verified", "reviewer_a", "reviewer_b", "resolver", "recheck"}
ARMS = ("current", "sql", "vitryc")
WITHHELD = "withheld-record"  # Cases built by hiding a record. Never counted as normal volume.
PLAN = {  # Defaults are the recommended sizes; see docs/pilot.md and design.py.
    "violations": 93,
    "clean": 93,
    "allowed_misses": 1,
    "allowed_false_alarms": 1,
    "timed_cases": 60,
    "withheld_cases": 30,
    "time_limit_seconds": 1800,
    "unresolved_percent": 10,
}


class Export(NamedTuple):
    folder: Path
    manifest: dict[str, Any]
    digest: str
    refunds: list[dict[str, Any]]
    coverage: list[dict[str, Any]]
    cases: list[dict[str, Any]]
    labels: dict[str, dict[str, str]]
    reviews: list[dict[str, Any]]

    @property
    def plan(self) -> dict[str, int]:
        return {**PLAN, **self.manifest.get("plan", {})}


def outside_git(path: Path) -> Path:
    path = Path(path).expanduser().absolute()
    if any((p / ".git").exists() for p in (path, *path.parents, *path.resolve().parents)):
        raise ValueError("Keep pilot data and private output outside Git")
    return path


def owner_only(path: Path, *, directory: bool = False) -> None:
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError(f"Use an owner-only {'folder' if directory else 'file'}: {path.name}")


def write_private(path: Path, data: str | bytes) -> None:
    raw = data.encode() if isinstance(data, str) else data
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)


def table(name: str, rows: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, FIELDS[name].split(), restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows({k: "" if v is None else v for k, v in row.items()} for row in rows)
    return out.getvalue()


def _rows(name: str, data: bytes) -> list[dict[str, Any]]:
    fields = FIELDS[name].split()
    stream = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    if next(stream, []) != fields:
        raise ValueError(f"{name}: expected exactly {','.join(fields)}")
    rows = []
    for number, cells in enumerate(stream, 2):
        if len(cells) != len(fields):
            raise ValueError(f"{name}:{number}: wrong number of columns")
        rows.append({key: cell or None for key, cell in zip(fields, cells)})
        if len(rows) > 10_000:
            raise ValueError(f"{name}: at most 10,000 rows; use a smaller window")
    return rows


def _integers(rows: list[dict[str, Any]], *fields: str) -> None:
    for row in rows:
        for field in fields:
            if row[field] is not None:
                if not row[field].isascii() or not row[field].isdecimal():
                    raise ValueError(f"{field}: use whole, non-negative numbers")
                row[field] = _int(int(row[field]))


def _need(rows: list[dict[str, Any]], *fields: str) -> None:
    if any(row[field] is None for row in rows for field in fields):
        raise ValueError(f"{', '.join(fields)} must not be blank")


def _manifest(raw: bytes) -> dict[str, Any]:
    m = document(raw.decode("utf-8"))
    required = {"schema", "evidence", "stage", "nonce", "policy", "strata", "registered_cases"}
    if (
        not isinstance(m, dict)
        or not required <= m.keys() <= required | {"plan", "authorization"}
        or m["schema"] != SCHEMA
        or m["evidence"] not in ("synthetic", "authorized_export")
        or m["stage"] not in ("past", "fresh")
        or not isinstance(m["nonce"], str)
        or len(m["nonce"]) < 32
        or not isinstance(m["policy"], dict)
        or set(m["policy"]) != {"currency", "action_cap_cents", "order_cap_cents"}
    ):
        raise ValueError(f"manifest.json does not match {SCHEMA}")
    policy = m["policy"]
    if len(policy["currency"]) != 3 or not policy["currency"].isupper():
        raise ValueError("policy.currency must be a three-letter code")
    if not 0 < _int(policy["action_cap_cents"]) or not 0 < _int(policy["order_cap_cents"]):
        raise ValueError("Policy limits must be positive cents")
    if not isinstance(m["strata"], dict) or not m["strata"]:
        raise ValueError("strata must give the number of eligible refunds in each group")
    if any(_int(count) < 1 for name, count in m["strata"].items() if _id(name)):
        raise ValueError("Every group needs at least one eligible refund")
    if WITHHELD in m["strata"]:
        raise ValueError(f"{WITHHELD} cases are built, not sampled, so they have no volume")
    plan = {**PLAN, **m.get("plan", {})}
    if set(plan) != set(PLAN) or any(_int(v) < 0 for v in plan.values()):
        raise ValueError("Unknown or invalid plan value")
    if plan["unresolved_percent"] > 10 or not 60 <= plan["time_limit_seconds"] <= 7200:
        raise ValueError("Unresolved limit is at most 10%; time limit is 1 to 120 minutes")
    if m["evidence"] == "authorized_export":
        auth = m.get("authorization")
        if (
            not isinstance(auth, dict)
            or set(auth) != {"reference", "purpose", "expires_on"}
            or any(not isinstance(v, str) or not v.strip() for v in auth.values())
            or auth["purpose"] != "offline_shadow_evaluation"
            or date.fromisoformat(auth["expires_on"]) < datetime.now(timezone.utc).date()
        ):
            raise ValueError("Real records need a written, unexpired authorization")
    return m


def load(directory: Path) -> Export:
    directory = Path(directory).expanduser().absolute()
    data = {}
    for name in ("manifest.json", *FIELDS):
        if name in OPTIONAL and not (directory / name).exists():
            continue
        with (directory / name).open("rb") as stream:
            data[name] = stream.read(4 * 1024 * 1024 + 1)
        if len(data[name]) > 4 * 1024 * 1024:
            raise ValueError(f"{name} is larger than 4 MiB")
    manifest = _manifest(data["manifest.json"])
    if manifest["evidence"] == "authorized_export":
        outside_git(directory)
        owner_only(directory, directory=True)
        for name in data:
            owner_only(directory / name)
    digest = sha256()
    for name in sorted(data):
        digest.update(name.encode() + b"\0" + len(data[name]).to_bytes(8, "big") + data[name])
    read = {n: _rows(n, data[n]) if n in data else [] for n in FIELDS}
    refunds, coverage, cases = read["refunds.csv"], read["coverage.csv"], read["cases.csv"]

    _integers(refunds, "issued_at", "seen_at", "amount_cents")
    _need(refunds, "order_id", "refund_id", "issued_at", "seen_at")
    for row in refunds:
        if row["seen_at"] < row["issued_at"]:
            raise ValueError("refunds.csv: a record cannot be seen before the refund was issued")
        if row["amount_cents"] == 0:
            raise ValueError("refunds.csv: leave an unknown amount blank, not zero")
        if row["outcome"] not in (None, "success", "failure"):
            raise ValueError("refunds.csv: outcome is success, failure or blank")
        if row["approval"] not in (None, "yes", "no"):
            raise ValueError("refunds.csv: approval is yes, no or blank")
        if row["currency"] and (len(row["currency"]) != 3 or not row["currency"].isupper()):
            raise ValueError("refunds.csv: use three-letter currency codes")
    _integers(coverage, "seen_at", "complete_through")
    _need(coverage, "order_id", "seen_at", "complete_through")
    if any(row["seen_at"] < row["complete_through"] for row in coverage):
        raise ValueError("coverage.csv: nobody can attest to a period that has not happened")

    _integers(cases, "known_at")
    _need(cases, *FIELDS["cases.csv"].split())
    names = [row["case_id"] for row in cases]
    if len(set(names)) != len(names) or not cases or len(cases) != manifest["registered_cases"]:
        raise ValueError("cases.csv: supply every registered case once")
    if len({row["order_id"] for row in cases}) != len(cases):
        raise ValueError("cases.csv: use at most one refund per order")
    unknown = {row["stratum"] for row in cases} - {*manifest["strata"], WITHHELD}
    if unknown:
        raise ValueError(f"cases.csv: groups missing from the manifest: {sorted(unknown)}")
    for name, count in manifest["strata"].items():
        if sum(row["stratum"] == name for row in cases) > count:
            raise ValueError(f"More sampled cases than eligible refunds in {name}")

    labels: dict[str, dict[str, str]] = {}
    for row in read["adjudications.csv"]:
        if row["case_id"] not in names or row["role"] not in ROLES or row["label"] not in LABELS:
            raise ValueError("adjudications.csv: unknown case, role or label")
        roles = labels.setdefault(row["case_id"], {})
        if row["role"] in roles:
            raise ValueError("adjudications.csv: one label per case and role")
        roles[row["role"]] = row["label"]

    reviews = read["reviews.csv"]
    _integers(reviews, "sequence", "active_seconds")
    _need(reviews, *FIELDS["reviews.csv"].split())
    seen: set[tuple[Any, ...]] = set()
    for row in reviews:
        if (
            row["case_id"] not in names
            or row["arm"] not in ARMS
            or row["label"] not in LABELS | {"abandoned"}
            or row["supported"] not in ("yes", "no")
            or not row["active_seconds"]
        ):
            raise ValueError("reviews.csv: unknown case, method, label or time")
        for key in ((row["case_id"], row["arm"]), (row["case_id"], "by", row["reviewer"])):
            if key in seen:
                raise ValueError("reviews.csv: each method and each reviewer sees a case once")
            seen.add(key)
    return Export(
        directory, manifest, digest.hexdigest(), refunds, coverage, cases, labels, reviews
    )


def dump(directory: Path, manifest: dict[str, Any], **tables: list[dict[str, Any]]) -> None:
    """Write an export folder (used for invented data and withheld-record copies)."""
    directory.mkdir(mode=0o700, parents=True)
    write_private(directory / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    for name in FIELDS:
        rows = tables.get(name.removesuffix(".csv"))
        if rows is not None:
            write_private(directory / name, table(name, rows))
