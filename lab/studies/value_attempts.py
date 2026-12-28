"""Experiment 70: attempt-specific reconstruction, not historical availability or authorship."""

from collections import Counter
from datetime import datetime
from pathlib import Path

from vitryc.adapters import document
from vitryc.integrations.connectors import GitHubRun
from vitryc.rules.contracts import claim


def _score(row, known):
    run, head, count, created, _, last = row["selection"]
    attempts = row["attempts"]
    if len(attempts) != count or not attempts or any("error" in a for a in attempts):
        return {"run": run, "excluded": "unavailable"}
    if attempts[0]["created_at"] != created or attempts[-1]["conclusion"] != last:
        return {"run": run, "excluded": "timestamp or final drift"}
    results = []
    reference = []
    for i, payload in enumerate(attempts, 1):
        trace = GitHubRun("pydantic/pydantic", head, 52902, run, i, known).normalize(payload)
        if not trace["events"] or payload["status"] != "completed":
            return {"run": run, "excluded": "identity or status mismatch"}
        results.append(claim(trace, "ci-v1", known, known)["status"])
        reference.append(
            {"success": "clear", "failure": "violation"}.get(payload["conclusion"], "unknown")
        )
    return dict(
        run=run,
        findings=results,
        reference=reference,
        argus_errors=sum(x != y for x, y in zip(results, reference)),
        latest_only_errors=sum(r != reference[-1] for r in reference[:-1]),
        changed_creation_times=sum(a["created_at"] != created for a in attempts),
    )


def _panel(rows, known):
    scored = [_score(row, known) for row in rows]
    complete = [r for r in scored if "reference" in r]
    return dict(
        runs=scored,
        excluded=len(rows) - len(complete),
        prior_attempts=sum(len(r["reference"]) - 1 for r in complete),
        transitions=dict(Counter(r["reference"][0] + "->" + r["reference"][-1] for r in complete)),
        latest_only_errors=sum(r["latest_only_errors"] for r in complete),
        argus_errors=sum(r["argus_errors"] for r in complete),
    )


def run():
    base = Path(__file__)
    original = document(base.with_name("attempts70.json").read_bytes())["runs"]
    follow = document(base.with_name("attempts70b.json").read_bytes())
    known = int(datetime.fromisoformat(follow["captured"]).timestamp())
    return {
        "experiment": 70,
        "scope": "Per-attempt results at collection; not a merge decision",
        "strict_original": dict(
            nominated=len(original),
            excluded=sum(any("error" in a for a in r["attempts"]) for r in original),
            mismatches=sum(
                a.get("error") == "identity mismatch" for r in original for a in r["attempts"]
            ),
        ),
        "new_window": {k: follow[k] for k in ("page_size", "overlap", "eligible", "excluded")},
        "diagnostic": _panel(follow["diagnostic"], known),
        "replication": _panel(follow["replication"], known),
    }
