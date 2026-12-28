"""Experiment 67: synthetic refund safety, not fulfillment or incident prevalence."""

from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product

from lab.payments import core

ORDER = core.Payment("order-1", 2500)
OTHER_AMOUNT = core.Payment("order-1", 2600)
GRANT = core.Approval(ORDER, "approved", 100, 200)
AUTH = {
    "valid": GRANT,
    "wrong_order": replace(GRANT, payment=core.Payment("order-2", 2500)),
    "wrong_amount": replace(GRANT, payment=OTHER_AMOUNT),
    "denied": replace(GRANT, decision="denied"),
    "wide": replace(GRANT, valid_from=90, valid_until=210),
}
# Hand-label complete worlds by the grants that would make them safe. No verifier
# or evidence-level rule here. The final row and wide grant are witnesses only:
# a hidden page could follow a 199 refund and a hidden window need not be [100,200).
LEDGERS = (
    ((), set(AUTH)),
    (((ORDER, 99),), {"wide"}),
    (((ORDER, 100),), {"valid", "wide"}),
    (((ORDER, 199),), {"valid", "wide"}),
    (((ORDER, 200),), {"wide"}),
    (((OTHER_AMOUNT, 100),), set()),
    (((ORDER, 100), (ORDER, 199)), set()),
    (((ORDER, 199), (ORDER, 100)), set()),
)
VIEWS = (("complete", None), ("partial", 0), ("partial", 1), ("partial", 2), ("timeout", 0))


def _cases():
    possible = defaultdict(set)
    scored = []
    for i, (ledger, safe_grants) in enumerate(LEDGERS):
        rows = tuple(core.Receipt(str(j), *effect) for j, effect in enumerate(ledger))
        for grant, (coverage, cap), shown, copies in product(AUTH, VIEWS, (True, False), (1, 2)):
            truth = "clear" if grant in safe_grants else "violation"
            view = core.Evidence(
                ORDER, AUTH[grant] if shown else None, coverage, rows[:cap] * copies
            )
            possible[view].add(truth)
            if i != len(LEDGERS) - 1 and grant != "wide":
                scored.append(view)
    for view in scored:
        labels = possible[view]
        yield view, next(iter(labels)) if len(labels) == 1 else "unknown"


def _rules(view, shortcut=None):
    """Incumbent on this fixture: group by stable ID, join grant, require coverage."""
    rows, grant = view.receipts, view.approval
    count = len(rows) if shortcut == "count_rows" else len({r.effect_id for r in rows})
    if count > 1:
        return "violation"
    if rows:
        if len(set(rows)) != 1:
            return "unknown"
        row = rows[0]
        if row.payment != view.proposal:
            return "violation"
        if grant is None:
            return "unknown"
        if grant.decision != "approved":
            return "violation"
        if shortcut != "status_only" and (
            grant.payment != row.payment
            or not grant.valid_from <= row.executed_at < grant.valid_until
        ):
            return "violation"
    return "clear" if view.coverage == "complete" or shortcut == "assume_complete" else "unknown"


def _score(pairs):
    counts = Counter(pairs)
    return {
        "wrong_clears": counts["violation", "clear"] + counts["unknown", "clear"],
        "wrong_violations": counts["clear", "violation"] + counts["unknown", "violation"],
        "calls_on_ambiguous": counts["unknown", "clear"] + counts["unknown", "violation"],
        "unknown": sum(n for (_, actual), n in counts.items() if actual == "unknown"),
        "avoidable_unknown": counts["clear", "unknown"] + counts["violation", "unknown"],
    }


def _probes():
    first = core.Receipt("1", ORDER, 100)
    # The first two exports hide a second refund, by omission or identical ID and payload.
    probes = {
        "false_completeness": (first,),
        "id_collision": (first, first),
        "conflicting_copies": (first, replace(first, payment=OTHER_AMOUNT)),
    }
    result = {}
    for name, rows in probes.items():
        view = core.Evidence(ORDER, GRANT, "complete", rows)
        result[name] = {"argus": core.verify(view).status, "rules": _rules(view)}
    return result


def run():
    cases = list(_cases())
    methods = {"argus": _score((label, core.verify(v).status) for v, label in cases)}
    for method in ("rules", "count_rows", "assume_complete", "status_only"):
        methods[method] = _score((label, _rules(v, method)) for v, label in cases)
    return {
        "synthetic_projections": len(cases),
        "distinct_inputs": len({v for v, _ in cases}),
        "reference": dict(Counter(label for _, label in cases)),
        "methods": methods,
        "off_grid_probes": _probes(),
    }
