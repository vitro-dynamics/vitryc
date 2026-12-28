"""22A–C: a bounded, synthetic history model. Never promotes a verifier finding."""

from dataclasses import asdict, replace
from itertools import combinations, product

from lab.payments.core import Approval, Receipt, verify

DEST = "scoped_destination_history"
PAGES = "remaining_destination_pages"
AUTH = "historical_authorization"
TIME = "execution_timestamp"
QUERIES = (DEST, PAGES, AUTH, TIME)
UNIT_COST = dict.fromkeys(QUERIES, 1)


def record(evidence):
    return {
        "proposal": asdict(evidence.proposal),
        "approval": asdict(evidence.approval) if evidence.approval else None,
        "destination": {
            "coverage": evidence.coverage,
            "receipts": [asdict(r) for r in evidence.receipts],
        },
    }


def candidates(evidence):
    needed = verify(evidence).next_observations
    if not needed or "authoritative_effect_record" in needed:
        return ()
    # Authorization can be read before knowing whether there was a payment.
    return tuple(q for q in QUERIES if q in needed or (q == AUTH and not evidence.approval))


def histories(evidence):
    """Generate fully observed examples for an unknown, not probabilities or real data."""
    if not candidates(evidence):
        return ()
    rows, auth, payment = evidence.receipts, evidence.approval, evidence.proposal
    known = next((r.executed_at for r in rows if r.executed_at is not None), None)
    start = known if known is not None else (auth.valid_from if auth else 1700000060)
    end = auth.valid_until if auth else start + 60
    times = (start, end) if rows and known is None else (start,)
    approvals = (
        [auth] if auth else [Approval(payment, d, start, end) for d in ("approved", "denied")]
    )
    if not auth and len(times) > 1:
        approvals.append(Approval(payment, "approved", start, end + 1))

    destinations = []
    if not rows:
        first, second = (Receipt(i, payment, start) for i in ("M1", "M2"))
        destinations = [(), (first,), (first, second)]
    else:
        extra = Receipt("M2" if rows[0].effect_id != "M2" else "M1", payment, start)
        for t in times:
            filled = tuple(replace(r, executed_at=t) if r.executed_at is None else r for r in rows)
            destinations.append(filled)
            if evidence.coverage == "partial":
                destinations.append(filled + (extra,))
    return tuple(
        replace(evidence, approval=a, coverage="complete", receipts=rs)
        for a, rs in product(approvals, destinations)
    )


def reveal(evidence, full, query):
    """Expose only the queried fields. Reading later pages cannot fill an earlier time."""
    if query == AUTH:
        return replace(evidence, approval=full.approval)
    if query == DEST:
        return replace(evidence, coverage="complete", receipts=full.receipts)
    if query == PAGES:
        return replace(
            evidence,
            coverage="complete",
            receipts=evidence.receipts + full.receipts[len(evidence.receipts) :],
        )
    if query == TIME:
        t = full.receipts[0].executed_at
        return replace(
            evidence,
            receipts=tuple(
                replace(r, executed_at=t) if r.effect_id == full.receipts[0].effect_id else r
                for r in evidence.receipts
            ),
        )
    raise ValueError("Unsupported observation")


def partition(evidence, worlds, query):
    groups = {}
    for world in worlds:
        groups.setdefault(reveal(evidence, world, query), []).append(world)
    return groups


def analyze(evidence, allowed=QUERIES):
    finding = verify(evidence)
    worlds = histories(evidence)
    witnesses = {}
    for world in worlds:
        witnesses.setdefault(verify(world).status, world)
    queries = {}
    for q in candidates(evidence):
        if q not in allowed:
            continue
        branches = []
        for visible, group in partition(evidence, worlds, q).items():
            branches.append(
                {
                    "evidence": record(visible),
                    "finding": asdict(verify(visible)),
                    "histories": len(group),
                }
            )
        solved = sum(b["finding"]["status"] != "unknown" for b in branches)
        kind = "decisive" if solved == len(branches) else "conditional" if solved else "never_alone"
        queries[q] = {"classification": kind, "responses": branches}
    state = "decided" if finding.status != "unknown" else "ambiguous" if worlds else "conflict"
    return {
        "finding": asdict(finding),
        "state": state,
        "histories": len(worlds),
        "witnesses": {k: record(v) for k, v in witnesses.items()},
        "queries": queries,
    }


def plan(evidence, costs=UNIT_COST, allowed=QUERIES):
    """Exhaustive small-domain search. Successful lookups, uniform weight per history."""
    worlds = histories(evidence)
    available = tuple(q for q in candidates(evidence) if q in allowed)
    if any(type(costs[q]) is not int or costs[q] < 0 for q in available):
        raise ValueError("Supply a nonnegative integer cost per lookup")

    def sufficient(subset):
        for world in worlds:
            visible = evidence
            for q in subset:
                visible = reveal(visible, world, q)
            if verify(visible).status == "unknown":
                return False
        return bool(worlds) or verify(evidence).status != "unknown"

    fixed = [
        (sum(costs[q] for q in subset), subset)
        for n in range(len(available) + 1)
        for subset in combinations(available, n)
        if sufficient(subset)
    ]
    if not fixed:
        return {"sufficient": False, "reason": "No permitted set resolves every modeled response."}

    def search(visible, group, remaining, metric):
        if verify(visible).status != "unknown":
            return 0, []
        choices = {}
        for q in remaining:
            rest = tuple(x for x in remaining if x != q)
            groups = partition(visible, group, q)
            tails = [search(v, g, rest, metric)[0] for v, g in groups.items()]
            if metric == "expected":
                # Keep an integer total until the root to preserve exact ties.
                choices[q] = costs[q] * len(group) + sum(tails)
            else:
                choices[q] = costs[q] + max(tails)
        best = min(choices.values())
        return best, [q for q, value in choices.items() if value == best]

    best = min(cost for cost, _ in fixed)
    result = {
        "sufficient": True,
        "fixed_cost": best,
        "fixed_sets": [list(s) for cost, s in fixed if cost == best],
    }
    for metric in ("expected", "worst"):
        cost, first = search(evidence, worlds, available, metric)
        result[metric] = {
            "cost": cost / max(1, len(worlds)) if metric == "expected" else cost,
            "first": first,
        }
    return result
