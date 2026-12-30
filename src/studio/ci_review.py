"""Record a nominated GitHub Actions attempt or check a push/PR pair in private Studio."""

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
from vitryc.adapters import _id, _int, document
from vitryc.execution import ExecutionStore, trace
from vitryc.sdk.claims import FORMAT, review_claim

EVENTS = ("push", "pull_request")


def pair_observation(repository: str, head: str, workflow: int, known: int, payload: dict) -> dict:
    """Require the complete listing for one workflow/head, with one run of each kind.

    The host selects the repository, workflow and immutable head. In this mode
    GitHub supplies the run IDs and current attempts, not a preselected attempt.
    Never choose the best of multiple runs or drop an unresolved observation.
    """
    GitHubRun(repository, head, workflow, 1, 1, known).validate_selection()
    _int(known)
    if not isinstance(payload, dict) or not isinstance(payload.get("workflow_runs"), list):
        raise ValueError("Expected a workflow run listing")
    rows = payload["workflow_runs"]
    count = _int(payload.get("total_count"))
    attempts = []
    mismatch = False
    for row in rows:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("repository"), dict)
            or "conclusion" not in row
        ):
            raise ValueError("Invalid workflow run")
        event = _id(row.get("event"))
        if row["conclusion"] is not None:
            _id(row["conclusion"])
        # Validate the entire row even if it is out of scope or the listing is incomplete.
        run = GitHubRun(
            row["repository"].get("full_name"),
            row.get("head_sha"),
            row.get("workflow_id"),
            row.get("id"),
            row.get("run_attempt"),
            known,
        )
        result = run.normalize(row)["events"][0]["facts"].get("result")
        if (run.repository, run.head, run.workflow) != (repository, head, workflow):
            mismatch = True
        elif event in EVENTS:
            attempts.append(
                dict(event=event, run_id=run.run_id, attempt=run.attempt, result=result)
            )

    attempts.sort(key=lambda row: EVENTS.index(row["event"]))
    if mismatch:
        coverage = "identity_mismatch"
    elif count != len(rows):
        coverage = "incomplete_listing"
    elif (
        len(attempts) != count
        or len({r["event"] for r in attempts}) != count
        or len({r["run_id"] for r in attempts}) != count
    ):
        coverage = "ambiguous_runs"
    elif count < len(EVENTS):
        coverage = "missing_run"
    elif any(not row["result"] for row in attempts):
        coverage = "unresolved_run"
    else:
        coverage = "complete"
    return dict(coverage=coverage, attempts=attempts)


def record_pair(
    root: Path,
    repository: str,
    head: str,
    workflow: int,
    known: int,
    payload: dict,
    proposal: str = "passed",
) -> dict:
    """Review a typed assertion about both runs. This is not a GitHub branch protection check."""
    observed = pair_observation(repository, head, workflow, known, payload)
    coverage = observed["coverage"]
    if proposal not in ("passed", "failed", "unknown"):
        raise ValueError("Expected passed, failed or unknown")
    fields = None
    if coverage in ("complete", "unresolved_run"):
        fields = dict(observed)
        if coverage == "complete":
            fields["successful_events"] = [
                row["event"] for row in observed["attempts"] if row["result"] == "success"
            ]
    return _record(
        root,
        dict(repository=repository, head=head, workflow=workflow),
        known,
        name=f"CI pair/{head[:12]}/{coverage}",
        source=f"github:{repository}:{workflow}:push+pull_request",
        observation=observed,
        fields=fields,
        question=dict(
            op="subset", claim=list(EVENTS), field="successful_events", proposal=proposal
        ),
    )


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
    return _record(
        root,
        selection,
        selector.known,
        name=f"CI/{selector.head[:12]}/{selector.run_id}/{selector.attempt}",
        source=f"github:{selector.repository}:{selector.workflow}:{selector.run_id}:{selector.attempt}",
        observation=dict(matched_attempt=bool(observed), result=result),
        fields=({"conclusion": result} if result else {}) if observed else None,
        question=dict(op="eq", claim="success", field="conclusion", proposal="passed"),
    )


def _record(root, selection, now, *, name, source, observation, fields, question):
    reviews = root / "reviews"
    reviews.mkdir(mode=0o700, exist_ok=True)
    with closing(ExecutionStore(root / "runs.sqlite3")) as store:
        with trace(name, store=store, metadata=selection) as session:
            session.set_decision(question["proposal"])
            session.step(
                "GitHub Actions observation",
                lambda: dict(observation, observed_at=now),
                effect="read",
                context=selection,
            )
            ref = dict(source=source, subject=session.run.id, revision=selection["head"])
            request = dict(
                expected=ref, at=now, known=now, positive="passed", negative="failed", **question
            )
            # Attest only to the instant observed. No live or future clearance.
            snapshot = dict(
                format=FORMAT,
                known=now,
                fields=fields or {},
                record=dict(ref=ref, valid_from=now, valid_until=now + 1, seen=now, revocation=None)
                if fields is not None
                else None,
            )
            review = review_claim(request, snapshot)
        with TemporaryDirectory(dir=reviews) as stage:
            for key, value in (("request", request), ("snapshot", snapshot), ("review", review)):
                (Path(stage) / f"{key}.json").write_text(json.dumps(value), encoding="utf8")
            Path(stage).rename(reviews / session.run.id)
    return dict(
        selection,
        recording=session.run.id,
        observation=observation,
        proposal=review["proposal"],
        binding=review["binding"],
        reason=review["reason"],
        reference=review["reference"],
        verdict=review["verdict"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("repository", "head", "workflow", "run-id", "attempt"):
        parser.add_argument(
            "--" + key,
            required=key not in ("run-id", "attempt"),
            type=str if key in ("repository", "head") else int,
        )
    parser.add_argument(
        "--pair",
        action="store_true",
        help="Review one push and one pull_request run from a complete workflow listing",
    )
    parser.add_argument("--proposal", choices=("passed", "failed", "unknown"))
    args = parser.parse_args()
    if args.pair:
        if args.run_id is not None or args.attempt is not None:
            parser.error("Do not mix a pair with an individual attempt")
    elif args.run_id is None or args.attempt is None or args.proposal is not None:
        parser.error("Supply --run-id and --attempt, or use --pair [--proposal LABEL]")
    os.umask(0o077)
    try:
        raw = sys.stdin.buffer.read(2_097_153)
        if len(raw) > 2_097_152:
            raise ValueError("Oversized export")
        now = int(time.time())
        if args.pair:
            result = record_pair(
                Path("/data"),
                args.repository,
                args.head,
                args.workflow,
                now,
                document(raw),
                args.proposal or "passed",
            )
        else:
            selector = GitHubRun(
                args.repository, args.head, args.workflow, args.run_id, args.attempt, now
            )
            result = record(Path("/data"), selector, document(raw))
    except (OSError, ValueError, RecursionError):
        parser.error(
            "Cannot record this workflow evidence. Check the selection, export and private volume."
        )
    print(json.dumps(result, indent=2))
    return {"supported": 0, "contradicted": 1}.get(result["reason"], 3)


if __name__ == "__main__":
    raise SystemExit(main())
