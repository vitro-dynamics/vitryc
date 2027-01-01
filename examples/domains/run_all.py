"""Run ten policy and guard fixtures with optional JSONL output (no external evidence review).

Usage:
    python -B -m examples.domains.run_all
    python -B -m examples.domains.run_all --jsonl .vitryc/domain-events.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from examples.domains.catalog import TEN_DOMAINS
from vitryc import ExecutionStore, JsonlSink


def run_all(*, jsonl_path: Path | None = None, with_audit: bool = False) -> list[dict[str, Any]]:
    sink = JsonlSink(jsonl_path) if jsonl_path is not None else None
    results: list[dict[str, Any]] = []
    with TemporaryDirectory() as tmp:
        store = ExecutionStore(Path(tmp) / "domains.sqlite3")
        try:
            for blueprint in TEN_DOMAINS:
                results.append(blueprint.run(store, sink=sink, with_audit=with_audit))
        finally:
            store.close()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jsonl", type=Path, default=None, help="Stream structured events to JSONL")
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Run unified vitryc.audit(policy=..., tool_robustness=True) on every domain at 0 live writes",
    )
    args = parser.parse_args(argv)
    print(json.dumps(run_all(jsonl_path=args.jsonl, with_audit=args.audit), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
