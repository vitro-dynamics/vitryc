"""Finite cross-domain fixtures and read-order experiments. No provider access."""

from collections import Counter
from itertools import permutations, product
import json
from pathlib import Path

from vitryc.rules.policy import evaluate, reconcile

PROFILES = json.loads(Path(__file__).with_name("policies.json").read_text(encoding="utf-8"))
PILOT = tuple(str(n) for n in range(23, 29))


def worlds(profile):
    options = profile["options"]
    for values in product(*options.values()):
        yield dict(zip(options, values))


def example(number):
    profile = PROFILES[number]
    rules, known = profile["rules"], profile["known"]
    paths = []
    for answers in worlds(profile):
        result = evaluate(rules, {**known, **answers})
        paths.append(
            {
                "answers": answers,
                "status": result["status"],
                "failed": [c["check"] for c in result["checks"] if c["status"] == "violation"],
            }
        )
    return {"profile": profile, "before": evaluate(rules, known), "paths": paths}


def choose(rules, visible, possible, costs):
    """Return total cost over equally weighted worlds and first read. No true world input."""
    if evaluate(rules, visible)["status"] != "unknown" or not costs:
        return 0, None
    scores = {}
    for key, price in costs.items():
        rest = {k: v for k, v in costs.items() if k != key}
        groups = {}
        for world in possible:
            groups.setdefault(json.dumps(world[key]), []).append(world)
        total = price * len(possible)
        for group in groups.values():
            updated = {**visible, key: group[0][key]}
            total += choose(rules, updated, group, rest)[0]
        scores[key] = total
    best = min(scores, key=scores.get)
    return scores[best], best


def run(profile, answers, method, prices, *, denied=(), failures=None, repriced=None):
    """Read once per permitted field. After a failed read fall back to fastest remaining."""
    if method not in ("adaptive", "checklist", "fastest", "all"):
        raise ValueError("Unknown strategy")
    visible = dict(profile["known"])
    rules = profile["rules"]
    possible = list(worlds(profile)) if method == "adaptive" else []
    costs = {k: prices[k] for k in profile["options"] if k not in denied}
    trace = []
    while costs and (method == "all" or evaluate(rules, visible)["status"] == "unknown"):
        if method == "adaptive" and not denied and all(t["outcome"] == "complete" for t in trace):
            _, key = choose(rules, visible, possible, costs)
        elif method in ("fastest", "adaptive"):
            key = min(costs, key=costs.get)
        else:
            key = next(iter(costs))
        outcome = (failures or {}).get(key, "complete")
        if outcome == "complete":
            visible[key] = answers[key]
            possible = [w for w in possible if w[key] == visible[key]]
        trace.append(
            {
                "field": key,
                "outcome": outcome,
                "cost": costs.pop(key),
                "status": evaluate(rules, visible)["status"],
            }
        )
        if repriced:
            costs = {k: repriced.get(k, v) for k, v in costs.items()}
    return {
        "status": evaluate(rules, visible)["status"],
        "reads": trace,
        "cost": sum(t["cost"] for t in trace),
        "evidence": visible,
    }


METHODS = ("checklist", "fastest", "adaptive", "all")


def prices_for(profile):
    return profile.get("prices", dict(zip(profile["options"], (6, 1, 3))))


def compare_profile(number):
    profile = PROFILES[number]
    costs = prices_for(profile)
    results = {}
    for method in METHODS:
        totals = Counter(reads=0, cost=0, clear=0, violation=0, unknown=0, disagreements=0)
        for answers in worlds(profile):
            path = run(profile, answers, method, costs)
            reference = evaluate(profile["rules"], {**profile["known"], **answers})
            totals.update(
                reads=len(path["reads"]),
                cost=path["cost"],
                disagreements=int(path["status"] != reference["status"]),
            )
            totals[path["status"]] += 1
        results[method] = dict(totals)
    # Stronger reference: choose a single order in hindsight, stopping on a verdict.
    # Score all six permutations before planning overhead.
    orders = []
    for order in permutations(costs):
        ordered = {**profile, "options": {k: profile["options"][k] for k in order}}
        paths = [run(ordered, w, "checklist", costs) for w in worlds(profile)]
        orders.append(
            {
                "order": list(order),
                "cost": sum(r["cost"] for r in paths),
                "reads": sum(len(r["reads"]) for r in paths),
            }
        )
    return {
        "name": profile["name"],
        "prices": costs,
        "methods": results,
        "best_static_in_hindsight": min(orders, key=lambda v: v["cost"]),
    }


def explore(number, evidence):
    """Select a modeled next observation without seeing a hidden answer."""
    if not isinstance(number, str) or number not in PROFILES:
        raise ValueError("Unknown profile")
    p = PROFILES[number]
    finding = evaluate(p["rules"], evidence)
    if any(evidence.get(k) != v for k, v in p["known"].items()):
        raise ValueError("The fixed starting evidence changed")
    compatible = [
        w for w in worlds(p) if all(k not in evidence or v == evidence[k] for k, v in w.items())
    ]
    if not compatible:
        raise ValueError("Outside the sample domain. Use evaluate for custom evidence.")
    prices = {k: v for k, v in prices_for(p).items() if k not in evidence}
    total, key = choose(p["rules"], evidence, compatible, prices)
    return {
        "finding": finding,
        "next": key,
        "prices": prices,
        "compatible": len(compatible),
        "expected_cost": total / len(compatible),
    }


def three_sources():
    profile = PROFILES["27"]
    costs = prices_for(profile)
    return {
        **compare_profile("27"),
        "model": "Eight equally weighted workflow histories; cost units per read.",
        "adaptive_paths": [run(profile, w, "adaptive", costs) for w in worlds(profile)],
    }


def failures():
    p = PROFILES["27"]
    field = "manifest.order"
    good = next(worlds(p))
    return {
        failure: {
            "otherwise_clear": run(p, good, "adaptive", prices_for(p), failures={field: failure}),
            "independent_breach": run(
                p,
                {**good, "queue.released_at": 90},
                "adaptive",
                prices_for(p),
                failures={field: failure},
            ),
        }
        for failure in ("partial", "timeout", "refused")
    }


def event(key, value, source="primary", scope="case-1"):
    return {"scope": scope, "source": source, "field": key, "value": value, "outcome": "complete"}


def conflicts():
    p = PROFILES["23"]
    full = {**p["known"], **next(worlds(p))}
    events = [event(k, v) for k, v in full.items()]
    events.append(event("bank.instrument", "card-8", "secondary"))

    def resolve(rank):
        authority = {k: {"primary": 2, "secondary": rank} for k in full}
        return reconcile(p["rules"], "case-1", events, authority)

    return {
        "same_authority": resolve(2),
        "primary_preferred": resolve(1),
        "secondary_preferred": resolve(3),
    }


def repricing():
    p = PROFILES["24"]
    good = next(worlds(p))
    initial = prices_for(p)
    changed = {"order.vendor": 2, "approval.reviewer": 15}
    return {
        "initial_prices": initial,
        "after_first": changed,
        "stable": run(p, good, "adaptive", initial),
        "repriced": run(p, good, "adaptive", initial, repriced=changed),
    }


def restrictions():
    p = PROFILES["25"]
    denied = ("diff.fields",)
    results = [run(p, w, "adaptive", prices_for(p), denied=denied) for w in worlds(p)]
    # A pair with identical visible evidence and different full verdicts witnesses impossibility.
    pair = {}
    for w, result in zip(worlds(p), results):
        if result["status"] == "unknown":
            label = evaluate(p["rules"], {**p["known"], **w})["status"]
            pair[label] = w
    return {
        "denied": denied,
        "unresolved": sum(r["status"] == "unknown" for r in results),
        "compatible_full_answers": pair,
        "paths": results,
    }


def inventory():
    p = PROFILES["36"]
    costs = prices_for(p)
    # A domain expert could implement this two-branch rule without any tree search.
    # It sees the count only after paying for that observation.
    direct = []
    for answers in worlds(p):
        count = "audit.count"
        keys = ["purchasing.reserve", "facilities.capacity"]
        evidence = {count: answers[count]}
        if evidence[count] > 5:
            keys.reverse()
        for key in keys:
            evidence[key] = answers[key]
            if evaluate(p["rules"], evidence)["status"] != "unknown":
                break
        direct.append(
            {
                "cost": sum(costs[k] for k in evidence),
                "reads": len(evidence),
                "status": evaluate(p["rules"], evidence)["status"],
            }
        )
    return {
        **compare_profile("36"),
        "handwritten_branch": {
            "threshold": 5,
            "cost": sum(v["cost"] for v in direct),
            "reads": sum(v["reads"] for v in direct),
            "statuses": [v["status"] for v in direct],
        },
        "design": "Constructed after the pilot to test response-dependent lookup order. Not held out.",
        "paths": [run(p, w, "adaptive", costs) for w in worlds(p)],
    }


def overhead():
    table = {}
    for number in PILOT:
        comparison = compare_profile(number)
        methods = comparison["methods"]
        cost = methods["adaptive"]["cost"]
        simple = min(methods[m]["cost"] for m in ("checklist", "fastest"))
        table[number] = {
            "simple": simple,
            "adaptive": cost,
            "headroom_per_case": (simple - cost) / 8,
            "headroom_vs_best_static": (comparison["best_static_in_hindsight"]["cost"] - cost) / 8,
            "including_planning": {str(fee): cost + fee * 8 for fee in (0, 1, 2)},
        }
    return {
        "units": "Assumed planning cost per investigation, not measured CPU time.",
        "profiles": table,
    }
