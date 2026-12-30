"""Offline support receipts. No execution store, provider, or agent is required to verify."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from secrets import compare_digest
import sys

from vitryc.adapters import _id, document
from vitryc.execution import RunRecord
from vitryc.sdk import Vitryc
from .differential import Question, compare, support


MAX_BYTES = 256 * 1024


def _encode(value) -> bytes:
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode("ascii")


def _receipt(client: Vitryc, question: Question, evidence: dict, statements: list) -> dict:
    if type(statements) is not list or not 2 <= len(statements) <= 64:
        raise ValueError("Supply a root and 1–63 branches")
    if evidence.get("run") != question.subject:
        raise ValueError("Unexpected subject")
    finding = client.verify(
        evidence, contract=question.contract, at=question.at, known=question.known
    )
    seen = set()
    rows = []
    for run_id, decision in statements:
        if _id(run_id) in seen or decision not in (question.positive, question.negative, None):
            raise ValueError("Duplicate run or invalid decision")
        seen.add(run_id)
        verdict = support(decision, finding["status"], question)
        rows.append({"run": run_id, "decision": decision, "support": verdict})
    return {
        "format": "vitryc-support-v1",
        "question": asdict(question),
        "contract_pin": client.contract_pin(question.contract),
        # Only the selected history at these cutoffs. Future corrections are not visible.
        "finding_sha256": sha256(_encode(finding)).hexdigest(),
        "reference_status": finding["status"],
        "observations": rows,
    }


def issue(
    client: Vitryc, question: Question, evidence: dict, original: RunRecord, *branches: RunRecord
) -> tuple[bytes, str]:
    """Issue canonical bytes and a detached digest. Keep the digest on a trusted channel."""
    report = compare(client, question, evidence, original, *branches)
    statements = []
    for row in report["runs"]:
        if not row["measured"]:
            raise ValueError("Refusing to issue a receipt for an incomplete run")
        label = row["decision"]
        # Do not package arbitrary provider output, even when set as a decision.
        statements.append(
            (row["run"], label if label in (question.positive, question.negative) else None)
        )
    data = _encode(_receipt(client, question, evidence, statements))
    if len(data) > MAX_BYTES:
        raise ValueError("Oversize receipt")
    return data, sha256(data).hexdigest()


def verify(data: bytes, *, pin: str, client: Vitryc, question: Question, evidence: dict) -> dict:
    """Recompute support for supplied observations, not their provenance or execution."""
    if (
        type(data) is not bytes
        or not 0 < len(data) <= MAX_BYTES
        or not isinstance(pin, str)
        or not compare_digest(sha256(data).hexdigest().encode("ascii"), pin.encode("utf-8"))
    ):
        raise ValueError("Receipt length or detached digest mismatch")
    try:
        parsed = document(data.decode("ascii"))
        rows = parsed["observations"]
        if type(rows) is not list:
            raise ValueError("Expected an observation list")
        statements = [(row["run"], row["decision"]) for row in rows]
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise ValueError("Malformed receipt") from exc
    expected = _receipt(client, question, evidence, statements)
    if data != _encode(expected):
        raise ValueError("Receipt differs from the independently recomputed finding")
    return expected


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversize input")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument(
        "--pin", required=True, help="Previously retained SHA-256 of the original bytes"
    )
    parser.add_argument(
        "--project",
        required=True,
        type=Path,
        help="Trusted local project with the expected contract",
    )
    parser.add_argument(
        "--question", required=True, type=Path, help="Operator-selected question JSON"
    )
    parser.add_argument(
        "--evidence", required=True, type=Path, help="Independently obtained evidence JSON"
    )
    args = parser.parse_args()
    try:
        result = verify(
            _read(args.receipt, MAX_BYTES),
            pin=args.pin,
            client=Vitryc(args.project),
            question=Question(**document(_read(args.question, MAX_BYTES).decode())),
            evidence=document(_read(args.evidence, 8 * 1024 * 1024).decode()),
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
        OverflowError,
    ) as exc:
        print("Not verified:", exc, file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "recomputed": True,
                "reference_status": result["reference_status"],
                "observations": result["observations"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
