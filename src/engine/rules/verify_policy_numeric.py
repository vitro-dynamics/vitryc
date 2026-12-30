"""Additional differential check: python -B -m tools.check_policy_numeric.

A three-value sample can disprove a definite answer, not prove that an unknown
is avoidable over all nonnegative integers. Verify soundness and next sufficiency.
"""

from collections import Counter
from itertools import product
from random import Random

from vitryc.rules.policy import evaluate, evaluate_observed

FIELDS = ("a", "b", "c", "d")


def formula(rng, size):
    if size == 1:
        a, b = rng.sample(FIELDS, 2)
        return ["label", rng.choice(("eq", "ne", "lt", "le")), a, b]
    op = rng.choice(("if", "all", "any") if size > 2 else ("all", "any"))
    cuts = [0, *sorted(rng.sample(range(1, size), 2 if op == "if" else 1)), size]
    return {op: [formula(rng, y - x) for x, y in zip(cuts, cuts[1:])]}


def truth(node, world):
    if isinstance(node, list):
        _, op, a, b = node
        x, y = world[a], world[b]
        return {"eq": x == y, "ne": x != y, "lt": x < y, "le": x <= y}[op]
    op, children = next(iter(node.items()))
    values = [truth(k, world) for k in children]
    if op == "all":
        return all(values)
    if op == "any":
        return any(values)
    return values[1] if values[0] else values[2]


def operands(node):
    if isinstance(node, list):
        return set(node[2:])
    return set().union(*(operands(child) for child in next(iter(node.values()))))


def main():
    rng = Random(834)
    worlds = [dict(zip(FIELDS, v)) for v in product(range(3), repeat=4)]
    counts = Counter()
    for _ in range(500):
        tree = formula(rng, rng.randint(6, 12))
        values = [(w, truth(tree, w)) for w in worlds]
        used = sorted(operands(tree))
        for mask in range(1 << len(used)):
            example = rng.choice(worlds)
            known = {k: example[k] for i, k in enumerate(used) if mask & (1 << i)}
            result = evaluate(tree, known)
            verdict = result["status"]
            counts["inputs"] += 1
            counts["definitive"] += verdict != "unknown"
            counts["newly_decisive"] += verdict != evaluate_observed(tree, known)["status"]
            answers = {}
            for w, answer in values:
                if any(w[k] != v for k, v in known.items()):
                    continue
                # Two completions agreeing on all requested fields must agree
                # on the verdict, including when nothing was requested.
                key = tuple(w[k] for k in result["next"])
                if answers.setdefault(key, answer) != answer or (
                    verdict != "unknown" and answer != (verdict == "clear")
                ):
                    raise AssertionError((tree, known, result, w))
    print(dict(counts))


if __name__ == "__main__":
    main()
