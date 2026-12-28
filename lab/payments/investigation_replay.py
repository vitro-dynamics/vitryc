"""22D: a simulated read-only source and replayable, append-only investigation trace."""

from dataclasses import asdict, dataclass, field
import json

from lab.payments.adapters import parse
from lab.payments.core import Evidence, verify
from lab.payments.planner import AUTH, DEST, PAGES, QUERIES, TIME, record, reveal

RULE = "single-payment/v1"


@dataclass(frozen=True)
class Source:
    snapshot: str
    scope: str  # synthetic account, intent and window binding
    full: Evidence
    permitted: tuple = QUERIES
    failures: dict = field(default_factory=dict)

    def lookup(self, visible, query, scope):
        if query not in QUERIES or query not in self.permitted or scope != self.scope:
            return "refused", visible
        if visible.proposal != self.full.proposal:
            return "scope_mismatch", visible
        if query in self.failures:
            failure = self.failures[query]
            if failure not in ("timeout", "partial", "conflict"):
                raise ValueError("Unsupported source failure")
            return failure, visible
        if query == AUTH:
            if visible.approval is not None or self.full.approval is None:
                return "unavailable", visible
            return "ok", reveal(visible, self.full, query)
        if query == TIME and (
            not visible.receipts
            or not self.full.receipts
            or self.full.receipts[0].executed_at is None
        ):
            return "unavailable", visible
        if query == DEST and visible.coverage not in ("missing", "timeout", "delivery_only"):
            return "unavailable", visible
        if query == PAGES and visible.coverage != "partial":
            return "unavailable", visible
        if self.full.coverage != "complete":
            return "partial", visible
        # A partial page must be a prefix of this snapshot, not another payment.
        for i, row in enumerate(visible.receipts):
            if i >= len(self.full.receipts):
                return "conflict", visible
            ref = self.full.receipts[i]
            if (
                row.effect_id != ref.effect_id
                or row.payment != ref.payment
                or row.executed_at not in (None, ref.executed_at)
            ):
                return "conflict", visible
        return "ok", reveal(visible, self.full, query)


def checkpoint(evidence):
    finding = asdict(verify(evidence))
    finding["next_observations"] = list(finding["next_observations"])
    return {"evidence": record(evidence), "finding": finding}


def investigate(initial, source, scope, queries):
    """Run an explicit sequence. Fixed plans may intentionally read past a verdict."""
    trace = {
        "rule": RULE,
        "scope": scope,
        "source": source.snapshot,
        "initial": checkpoint(initial),
        "events": [],
    }
    visible = initial
    for q in queries:
        outcome, visible = source.lookup(visible, q, scope)
        trace["events"].append({"query": q, "outcome": outcome, **checkpoint(visible)})
    return trace


def replay(trace):
    """Recheck recorded decisions without accessing a source. Not an authenticity check."""
    if trace["rule"] != RULE:
        raise ValueError("Unsupported rule version")
    statuses = []
    previous = None
    for step in [trace["initial"], *trace["events"]]:
        visible = parse(step["evidence"])
        if previous is not None and step["outcome"] != "ok" and visible != previous:
            raise ValueError("Unsuccessful read changed evidence")
        if checkpoint(visible)["finding"] != step["finding"]:
            raise ValueError("Recorded finding does not reproduce")
        statuses.append(step["finding"]["status"])
        previous = visible
    return statuses


def encoded_size(value):
    return len(json.dumps(value, separators=(",", ":")).encode("utf-8"))
