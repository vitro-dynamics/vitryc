"""Import one nominated GitHub Actions observation into private, local Studio."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

from vitryc import GitHubRun
from vitryc.adapters import document
from vitryc.execution import ExecutionStore, trace
from vitryc.sdk.claims import FORMAT, review_claim


def record(root: Path, selector: GitHubRun, payload: dict) -> dict:
    """Record an operator's CI-success assertion, not a deployment or agent identity."""
    observed = selector.normalize(payload)["events"]
    result = observed[0]["facts"].get("result") if observed else None
    selection = dict(
        repository=selector.repository,
        head=selector.head,
        workflow=selector.workflow,
        run_id=selector.run_id,
        attempt=selector.attempt,
    )
    name = f"CI/{selector.head[:12]}/{selector.run_id}/{selector.attempt}"
    reviews = root / "reviews"
    reviews.mkdir(mode=0o700, exist_ok=True)
    with closing(ExecutionStore(root / "runs.sqlite3")) as store:
        with trace(name, store=store, metadata=selection) as session:
            session.set_decision("passed")
            session.step(
                "GitHub Actions observation",
                lambda: {
                    "matched_attempt": bool(observed),
                    "result": result,
                    "observed_at": selector.known,
                },
                effect="read",
                context=selection,
            )
            ref = dict(
                source=f"github:{selector.repository}:{selector.workflow}:{selector.run_id}:{selector.attempt}",
                subject=session.run.id,
                revision=selector.head,
            )
            now = selector.known
            request = dict(
                expected=ref,
                at=now,
                known=now,
                field="conclusion",
                op="eq",
                claim="success",
                positive="passed",
                negative="failed",
                proposal="passed",
            )
            # Only attest to this instant of observation. No live or future clearance.
            snapshot = dict(
                format=FORMAT,
                known=now,
                fields={"conclusion": result} if result else {},
                record=dict(ref=ref, valid_from=now, valid_until=now + 1, seen=now, revocation=None)
                if observed
                else None,
            )
            review = review_claim(request, snapshot)
        with TemporaryDirectory(dir=reviews) as stage:
            for key, value in (("request", request), ("snapshot", snapshot), ("review", review)):
                (Path(stage) / f"{key}.json").write_text(json.dumps(value), encoding="utf8")
            Path(stage).rename(reviews / session.run.id)
    return dict(
        selection, recording=session.run.id, reason=review["reason"], verdict=review["verdict"]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("repository", "head", "workflow", "run-id", "attempt"):
        parser.add_argument(
            "--" + key, required=True, type=str if key in ("repository", "head") else int
        )
    args = parser.parse_args()
    os.umask(0o077)
    try:
        raw = sys.stdin.buffer.read(2_097_153)
        if len(raw) > 2_097_152:
            raise ValueError("Oversized export")
        result = record(
            Path("/data"), GitHubRun(**vars(args), known=int(time.time())), document(raw)
        )
    except (OSError, ValueError, RecursionError):
        parser.error(
            "Cannot record this workflow attempt. Check the selection, export and private volume."
        )
    print(json.dumps(result, indent=2))
    return {"supported": 0, "contradicted": 1}.get(result["reason"], 3)


if __name__ == "__main__":
    raise SystemExit(main())
