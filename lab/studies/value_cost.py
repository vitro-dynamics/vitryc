"""Experiment 68: price every one- and two-source surcharge on small release policies."""

from functools import lru_cache
from itertools import combinations, permutations, product
from math import prod

from lab.studies.measure import BRANCH, ROUTED
from vitryc.rules.policy import evaluate
from vitryc.rules.strategy import compile_plan, follow


def _passed(key):
    return [key, "eq", key, "pass"]


NESTED = ("production", "emergency", "commander", "board", "tests")
REQUIRED = ("lint", "unit", "acceptance", "approval", "build")
# The label functions see full histories, not policy outputs or execution traces.
POLICIES = {
    "fast_track": (
        BRANCH,
        ROUTED,
        lambda fast, unit, acceptance, approval, build: (unit or acceptance)
        if fast
        else (approval and build),
    ),
    "nested_release": (
        NESTED,
        {
            "if": [
                _passed("production"),
                {"if": [_passed(k) for k in ("emergency", "commander", "board")]},
                _passed("tests"),
            ]
        },
        lambda prod, emergency, commander, board, tests: (commander if emergency else board)
        if prod
        else tests,
    ),
    "all_required": (REQUIRED, {"all": [_passed(k) for k in REQUIRED]}, lambda *bits: all(bits)),
}
MIXES = ("uniform", "rare_first", "frequent_first")
MASS = 10**5


def _weights(keys, histories):
    rates = {"emergency": 1, "approval": 8, "board": 8, "commander": 8}
    tail = tuple(rates.get(k, 9) for k in keys[1:])
    return {
        name: [prod(p if case[k] else 10 - p for k, p in zip(keys, probs)) for case in histories]
        for name, probs in zip(MIXES, [(5,) * 5, (1, *tail), (9, *tail)])
    }


def _prices(keys):
    yield 1, (), (1,) * len(keys)
    for ratio in (2, 8):
        for size in (1, 2):
            for expensive in combinations(keys, size):
                yield ratio, expensive, tuple(ratio if k in expensive else 1 for k in keys)


def _counts(keys, cases, weights, execute):
    """Validate every trace, then count reads by source under each probability mix."""
    paths = []
    for case, label in cases:
        status, reads = execute(case)
        if status != label or len(set(reads)) != len(reads) or not set(reads) <= set(keys):
            raise ValueError(f"Invalid execution: {case}, {label}, {status}, {reads}")
        paths.append(reads)
    return {
        mix: tuple(sum(w for path, w in zip(paths, mass) if k in path) for k in keys)
        for mix, mass in weights.items()
    }


def _fixed_counts(keys, rules, cases, weights):
    # Same policy and stop/skip semantics for all 120 priorities. Cache only observed facts.
    @lru_cache(None)
    def view(observed):
        return evaluate(rules, {"pass": 1, **dict(observed)})

    def execute(case, order):
        known = {}
        while True:
            result = view(tuple(sorted(known.items())))
            if result["status"] != "unknown":
                return result["status"], list(known)
            key = next(k for k in order if k in result["next"])
            known[key] = case[key]

    return [
        _counts(keys, cases, weights, lambda case, order=order: execute(case, order))
        for order in permutations(keys)
    ]


def _score(counts, prices):
    return sum(n * price for n, price in zip(counts, prices)), sum(counts)


def _sweep(keys, rules, truth):
    histories = [dict(zip(keys, bits)) for bits in product((0, 1), repeat=len(keys))]
    cases = [(h, "clear" if truth(*h.values()) else "violation") for h in histories]
    weights = _weights(keys, histories)
    fixed = _fixed_counts(keys, rules, cases, weights)
    for ratio, expensive, prices in _prices(keys):
        model = {
            "rules": rules,
            "known": {"pass": 1},
            "permitted": list(keys),
            "sources": {
                k: {"choices": [0, 1], "cost": price, "exposure": 0}
                for k, price in zip(keys, prices)
            },
        }
        plan = compile_plan(model)
        planner = _counts(keys, cases, weights, lambda h: follow(plan, h))
        # permutations(keys) is already in declaration-index order for the last tie break.
        frozen = min(fixed, key=lambda counts: _score(counts["uniform"], prices))
        for mix in MIXES:
            yield {
                "mix": mix,
                "ratio": ratio,
                "expensive": list(expensive),
                "planner": _score(planner[mix], prices),
                "fixed": _score(frozen[mix], prices),
                "refit": min(_score(counts[mix], prices) for counts in fixed),
            }


def _reduction(planner, baseline):
    return round(100 * (baseline - planner) / baseline, 3)


def _summary(rows):
    def total(arm, index=0):
        return sum(row[arm][index] for row in rows)

    def reduction(row):
        return _reduction(row["planner"][0], row["fixed"][0])

    def example(row):
        return {
            "ratio": row["ratio"],
            "expensive": row["expensive"],
            "reduction_pct": reduction(row),
            "cost": {arm: row[arm][0] / MASS for arm in ("planner", "fixed", "refit")},
        }

    planner, fixed = total("planner"), total("fixed")
    scale = MASS * len(rows)
    differences = [r["fixed"][0] - r["planner"][0] for r in rows]
    return {
        "means": {
            arm: dict(cost=round(total(arm) / scale, 5), reads=round(total(arm, 1) / scale, 5))
            for arm in ("planner", "fixed", "refit")
        },
        "reduction_pct": _reduction(planner, fixed),
        "vs_refit_pct": _reduction(planner, total("refit")),
        "by_ratio_pct": {
            str(ratio): _reduction(
                sum(r["planner"][0] for r in rows if r["ratio"] == ratio),
                sum(r["fixed"][0] for r in rows if r["ratio"] == ratio),
            )
            for ratio in (1, 2, 8)
        },
        "wins": sum(d > 0 for d in differences),
        "ties": differences.count(0),
        "losses": sum(d < 0 for d in differences),
        "best": example(max(rows, key=reduction)),
        "worst": example(min(rows, key=reduction)),
        "threshold_met": 10 * planner <= 9 * fixed,
    }


def run():
    panels = {}
    for name, policy in POLICIES.items():
        rows = list(_sweep(*policy))
        mixes = {mix: _summary([r for r in rows if r["mix"] == mix]) for mix in MIXES}
        panels[name] = {"mixes": mixes, "retain": all(m["threshold_met"] for m in mixes.values())}
    return {
        "experiment": 68,
        "unit": "synthetic additive read cost; no time or money measured",
        "histories_per_policy": 32,
        "schedules_per_policy": 31,
        "priorities_per_policy": 120,
        "errors_or_unknowns": 0,  # _counts fails closed before returning a report.
        "policies": panels,
    }
