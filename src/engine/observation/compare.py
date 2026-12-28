"""Compare validated host observations, without aligning unrelated tool attempts by position."""

from typing import Optional
from vitryc.types import Document
from .runtime import replay


def compare_traces(
    before: Document,
    after: Document,
    *,
    before_checkpoint: Optional[str] = None,
    after_checkpoint: Optional[str] = None,
) -> Document:
    """Attempt IDs must share a naming convention. Neither side proves a business outcome."""
    left = replay(before, checkpoint=before_checkpoint)
    right = replay(after, checkpoint=after_checkpoint)
    a, b = before["events"], after["events"]
    common = next(
        (i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), min(len(a), len(b))
    )

    def index(rows):
        calls, results, neural = {}, {}, []
        for row in rows:
            if row["kind"] == "call":
                calls[row["id"]] = row
            elif row["kind"] == "result":
                results[row["id"]] = row
            elif row["kind"] == "neural":
                neural.append(row["digest"])
        return calls, results, neural

    calls, results, diagnostics = index(a)
    later, returns, probes = index(b)
    changes = []
    for key in sorted(calls.keys() | later.keys()):
        if key not in calls or key not in later:
            fields = ["added" if key in later else "removed"]
        else:
            fields = []
            if calls[key]["tool"] != later[key]["tool"]:
                fields.append("tool")
            if calls[key]["digest"] != later[key]["digest"]:
                fields.append("arguments")
            if (key in results) != (key in returns):
                fields.append("result_observed" if key in returns else "result_missing")
            elif key in results:
                if results[key]["digest"] != returns[key]["digest"]:
                    fields.append("result")
                if results[key]["ok"] != returns[key]["ok"]:
                    fields.append("status")
        if fields:
            changes.append({"attempt": key, "changed": fields})

    def comparison(x, y):
        if not x or not y:
            return "unobserved"
        return "same" if x == y else "different"

    return {
        "same_run_id": left["run"] == right["run"],
        "common_event_prefix": common,
        "first_different_step": None if a == b else common + 1,
        "attempt_changes": changes,
        "pending_before": left["pending"],
        "pending_after": right["pending"],
        "neural_commitments": comparison(diagnostics, probes),
        "response_bytes": comparison(left["response_sha256"], right["response_sha256"]),
    }
