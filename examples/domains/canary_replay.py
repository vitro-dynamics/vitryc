"""Would global telemetry have changed this scripted rollout? No traffic moves.

python -m examples.domains.canary_replay --out .vitryc/canary
python -m examples.domains.canary_replay --check .vitryc/canary
"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import mkdtemp

from examples.domains import cloud_deploy
from examples.domains._comparison import guard_proof, stored_run
from vitryc import ExecutionStore, JsonlSink
from vitryc.sdk.claims import review_claim


def capture(directory: Path) -> None:
    sink = JsonlSink(directory / "events.jsonl")
    with closing(ExecutionStore(directory / "traces.sqlite3")) as store:
        result = cloud_deploy.run_playbook(store, sink=sink)
    report = {"branches": result["branches"], "guard": result["guard"]}
    (directory / "review.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def check(directory: Path) -> dict:
    """Recompute saved receipts and match them to the fixture and the stored executions."""
    report = json.loads((directory / "review.json").read_text(encoding="utf-8"))
    branches = report["branches"]
    db = directory / "traces.sqlite3"
    if not db.is_file():
        raise FileNotFoundError(db)
    decisions = {"original": "promote_100", "control": "promote_100", "edited": "rollback_canary"}
    if set(branches) != set(decisions):
        raise ValueError("Expected the original, unchanged control and edited fork")
    with closing(ExecutionStore(db)) as store:
        runs = {name: stored_run(store, branch["run_id"]) for name, branch in branches.items()}
    if guard_proof(**runs, tool="promote_traffic") != report["guard"]:
        raise ValueError("Guard proof does not match the stored write spans")
    for name, run in runs.items():
        branch = branches[name]
        if branch["decision"] != run.decision or run.decision != decisions[name]:
            raise ValueError(f"Unexpected decision in {name}")
        expected_health = (
            {"error_rate_bps": 47, "probe": "global"}
            if name == "edited"
            else {"error_rate_bps": 2, "probe": "us-east-only"}
        )
        health = [s.output for s in run.spans if s.name == "read_canary_health"]
        if health != [expected_health]:
            raise ValueError(f"Unexpected health reading in {name}")
        cases = branch["cases"]
        for case in cases.values():
            review_claim(
                case["question"], case["snapshot"], check=json.dumps(case["receipt"]).encode()
            )
        if (
            cases != cloud_deploy.OBSERVATION.reviews(run.decision)
            or run.evidence != {"cutoff": "later", "cases": cases}
            or run.evidence_status != cases["later"]["receipt"]["reason"]
        ):
            raise ValueError(f"Review differs from the fixture or stored evidence in {name}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="Create a new results directory")
    mode.add_argument(
        "--check", type=Path, help="Recheck saved receipts without rerunning the agent"
    )
    args = parser.parse_args(argv)
    try:
        directory = args.check
        if directory is None:
            if args.out is not None:
                directory = args.out
                directory.mkdir(parents=True, exist_ok=False)
            else:
                directory = Path(mkdtemp(prefix="canary-", dir=Path.cwd()))
            capture(directory)
        report = check(directory)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    print("Synthetic checkout-api:sha-9a81f · 10 bps limit · regional 2 bps → global 47 bps")
    print(
        "Global observation first seen at T102. T105 is hindsight, not evidence available at T100."
    )
    print("Branch     Decision          T100       T105           No record     Wrong window")
    for name in ("original", "control", "edited"):
        branch = report["branches"][name]
        reasons = [
            branch["cases"][key]["receipt"]["reason"]
            for key in ("then", "later", "absent", "wrong-window")
        ]
        print(f"{name:10} {branch['decision']:17} " + "{:<10} {:<14} {:<13} {}".format(*reasons))
    print("Not seen, unavailable and wrong revision all mean unknown.")
    print("Unchanged fork: promote_traffic blocked, span", report["guard"]["blocked_span_id"])
    print("Edited fork: no write span. Rollback is a label only; no traffic moved.")
    print(
        "Suggested regression test: hold promotion until the matching global window is available."
    )
    print("Rechecked receipts and stored spans:", directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
