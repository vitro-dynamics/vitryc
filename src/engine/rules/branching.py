"""Constructed separation between fixed priorities with skipping and conditional ordering."""

from itertools import permutations, product

from vitryc.rules.strategy import compile_plan, follow
from vitryc.rules.policy import evaluate


def compare_orders():
    return {"fee_sweep": [_compare(fee) for fee in (1, 2, 4)]}


def _compare(fee):
    # Two routes to acceptance. The selected environment changes which independent
    # verification is sufficient alone and which needs a third corroborating check.
    fields = ("mode", "local", "remote", "witness")

    def term(name):
        return [name, "eq", name, "yes"]

    def route(first, second):
        return {"any": [term(first), {"all": [term(second), term("witness")]}]}

    rules = {"if": [term("mode"), route("local", "remote"), route("remote", "local")]}
    sources = {
        k: {"choices": ["yes", "no"], "cost": 1 if k == "mode" else fee, "exposure": 0}
        for k in fields
    }
    plan = compile_plan(
        {"known": {"yes": "yes"}, "rules": rules, "sources": sources, "permitted": list(fields)}
    )
    worlds = [dict(zip(fields, v)) for v in product(("yes", "no"), repeat=4)]

    def label(r):
        primary, secondary = ("local", "remote") if r["mode"] == "yes" else ("remote", "local")
        return (
            "clear" if r[primary] == "yes" or r[secondary] == r["witness"] == "yes" else "violation"
        )

    # Even the fixed competitor gets a perfect test for irrelevant fields over the
    # full truth table. It may skip them without cost, but cannot reorder other reads.
    def fixed(order, world):
        possible = worlds
        reads = 0
        for key in order:
            if len({label(w) for w in possible}) == 1:
                break
            relevant = any(
                label(w) != label({**w, key: "no" if w[key] == "yes" else "yes"}) for w in possible
            )
            if relevant:
                possible = [w for w in possible if w[key] == world[key]]
                reads += sources[key]["cost"]
        if {label(w) for w in possible} != {label(world)}:
            raise ValueError("Fixed priority did not decide")
        return reads

    orders = [(sum(fixed(order, w) for w in worlds), order) for order in permutations(fields)]
    results = []
    for w in worlds:
        status, reads = follow(plan, w)
        primary, secondary = ("local", "remote") if w["mode"] == "yes" else ("remote", "local")
        hand = ["mode", primary]
        if w[primary] == "no":
            hand.append(secondary)
            if w[secondary] == "yes":
                hand.append("witness")
        check = evaluate(rules, {"yes": "yes", **{k: w[k] for k in hand}})
        if label(w) != status or status != check["status"]:
            raise ValueError("Checklist or compiler disagrees with truth table")
        results.append({"answers": w, "generated": reads, "handwritten": hand, "status": status})

    def cost(method):
        return sum(sources[k]["cost"] for r in results for k in r[method])

    return {
        "mode_fee": 1,
        "other_fee": fee,
        "worlds": len(worlds),
        "fixed_priorities": len(orders),
        "best_fixed_cost": min(orders)[0],
        "best_fixed_order": list(min(orders)[1]),
        "generated_cost": cost("generated"),
        "handwritten_cost": cost("handwritten"),
        "cases": results if fee == 1 else [],
        "limits": "Constructed example; free logical skipping, uniform histories. Not an advantage over expert branching or a novelty claim.",
    }
