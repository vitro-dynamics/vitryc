"""Export a private Studio packet or reproduce two findings from their original source."""

from __future__ import annotations

from argparse import ArgumentParser
import os
from pathlib import Path
import sqlite3
import sys
from typing import Union

from vitryc import Vitryc
from vitryc.adapters import document
from vitryc.playback import MAX_BYTES, MAX_RECEIPT
from vitryc.types import Document


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input too large")
    return data


def _save(path: Path, data: bytes) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--pin", required=True, help="Independently approved contract pin")
    parser.add_argument("--run", required=True)
    parser.add_argument("--at", type=int, required=True)
    parser.add_argument("--known", type=int, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trace", type=Path, help="Minimal trace, not a bound graph")
    source.add_argument("--version", type=int, help="Saved contract graph version")
    action = parser.add_subparsers(dest="action", required=True)
    export = action.add_parser("export")
    export.add_argument("output", type=Path, help="New private file (includes visible facts)")
    verify = action.add_parser("verify")
    verify.add_argument("review", type=Path)
    verify.add_argument("--packet-pin", required=True, help="Independently retained export digest")
    args = parser.parse_args()
    try:
        src: Union[Document, int]
        if args.trace is not None:
            trace = document(_read(args.trace, MAX_BYTES).decode("utf-8"))
            if not isinstance(trace, dict):
                raise ValueError("Expected a trace object")
            src = trace
        else:
            src = args.version
        packet = Vitryc(args.project).playback(
            args.run, source=src, contract=args.contract, pin=args.pin, at=args.at, known=args.known
        )
        if args.action == "export":
            _save(args.output, packet.data)
            print(packet.pin)
        else:
            review = packet.verify_review(_read(args.review, MAX_RECEIPT), pin=args.packet_pin)
            print(
                f"Reproduced T{review['before']} {review['previous']} → T{review['after']} {review['current']}. Reviewer statements not authenticated. No authorization."
            )
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, sqlite3.Error) as exc:
        print(
            f"Playback failed ({type(exc).__name__}). Check scope, pins, input format and output path.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
