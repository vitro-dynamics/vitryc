"""python -B -m engineering.shadow {demo,check,run,verify}. See docs/Shadow-126.md."""

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Optional

from vitryc.adapters import document

from engineering.shadow import synthetic
from engineering.shadow.intake import IntakeError, load
from engineering.shadow.score import evaluate


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, allow_nan=False) + "\n"


def _new_file(path: Path, source: Path, text: str) -> None:
    """Owner-only, never replaces a file and never lands beside the source records."""
    if path.resolve().is_relative_to(source.resolve()):
        raise IntakeError("output: choose a path outside the export directory")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(text)


def _in_repository(path: Path) -> bool:
    here = path.resolve()
    return any((parent / ".git").exists() for parent in (here, *here.parents))


def _main(argv: Optional[list[str]]) -> int:
    parser = argparse.ArgumentParser(prog="python -m engineering.shadow", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="write a synthetic export").add_argument(
        "directory", type=Path
    )
    commands.add_parser("check", help="validate an export without findings").add_argument(
        "directory", type=Path
    )
    run = commands.add_parser("run", help="print the aggregate report")
    run.add_argument("directory", type=Path)
    run.add_argument("--out", type=Path, help="write the aggregate to a new file instead")
    run.add_argument("--private-cases", type=Path, help="also write findings with case IDs")
    verify = commands.add_parser("verify", help="recompute an aggregate and compare it")
    verify.add_argument("directory", type=Path)
    verify.add_argument("report", type=Path)
    args = parser.parse_args(argv)

    if args.command == "demo":
        synthetic.write(args.directory)
        return 0
    if args.command == "run" and args.private_cases and _in_repository(args.private_cases):
        raise IntakeError("--private-cases: choose a path outside any Git repository")
    export = load(args.directory)
    if export.evidence == "authorized_export" and _in_repository(args.directory):
        raise IntakeError("export: move authorized records outside the Git repository")
    if args.command == "check":
        # Safe to run before adjudication: no finding is computed.
        summary = {
            "valid": True,
            "evidence": export.evidence,
            "registered_cases": len(export.cases),
            "refund_versions": len(export.refunds),
            "contradictory_orders": len(export.contradictory_orders),
            "exact_duplicate_rows_ignored": export.exact_duplicates,
            "cases_with_any_adjudication": len(export.adjudications),
            "review_timing": "not_supplied" if export.reviews is None else "supplied",
            "input_sha256": export.digest,
        }
        sys.stdout.write(_dump(summary))
        return 0
    report = evaluate(export)
    if args.command == "verify":
        try:
            recorded = document(args.report.read_text("utf-8"))
        except (ValueError, RecursionError):
            raise IntakeError("report: expected UTF-8 JSON without repeated keys") from None
        if not isinstance(recorded, dict):
            raise IntakeError("report: expected a JSON object")
        fields = sorted(
            k
            for k in {*recorded, *report.aggregate}
            if k not in recorded
            or k not in report.aggregate
            or _dump(recorded[k]) != _dump(report.aggregate[k])
        )
        # Name only fields this tool defines; a foreign report may hold anything.
        known = [k for k in fields if k in report.aggregate]
        sys.stdout.write(_dump({"reproduced": not fields, "different": known}))
        return 1 if fields else 0
    if args.private_cases:
        _new_file(args.private_cases, args.directory, _dump([asdict(c) for c in report.cases]))
    if args.out:
        _new_file(args.out, args.directory, _dump(report.aggregate))
    else:
        sys.stdout.write(_dump(report.aggregate))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    try:
        return _main(argv)
    except IntakeError as exc:
        message = str(exc)
    except OSError as exc:
        message = f"file error: {exc.strerror}"
    except (ValueError, sqlite3.Error):
        message = "evaluation failed; no report was produced"  # Text could repeat a record.
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
