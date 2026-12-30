"""Run all four high-risk domain playbooks with optional structured JSONL log sink output.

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

from examples.domains import clinical_triage, cloud_deploy, contract_compliance, treasury_wire
from vitryc import ExecutionStore, JsonlSink

PLAYBOOKS = (clinical_triage, treasury_wire, cloud_deploy, contract_compliance)


def run_all(*, jsonl_path: Path | None = None) -> list[dict[str, Any]]:
    sink = JsonlSink(jsonl_path) if jsonl_path is not None else None
    results: list[dict[str, Any]] = []
    with TemporaryDirectory() as tmp:
        store = ExecutionStore(Path(tmp) / "domains.sqlite3")
        try:
            for mod in PLAYBOOKS:
                results.append(mod.run_playbook(store, sink=sink))
        finally:
            store.close()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jsonl", type=Path, default=None, help="Stream structured events to JSONL")
    args = parser.parse_args(argv)
    print(json.dumps(run_all(jsonl_path=args.jsonl), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
