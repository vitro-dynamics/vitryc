"""Bounded audit of nested policy decisions. Run: python -m tools.check_policy_math"""

from collections import Counter
from itertools import combinations, product

from vitryc.rules.policy import evaluate


GATES = {"all": 2, "any": 2, "if": 3}
LEAVES = [[x, op, x, "one"] for x in "xyz" for op in ("eq", "ne")]


def formulas():
    simple = [{op: list(args)} for op, n in GATES.items() for args in product(LEAVES, repeat=n)]
    yield from simple
    for op, n in GATES.items():
        for i in range(n):
            for rest in product(LEAVES, repeat=n - 1):
                for inner in simple:
                    yield {op: [*rest[:i], inner, *rest[i:]]}


def variables(node):
    if isinstance(node, list):
        return {node[2]}
    return set().union(*(variables(child) for child in next(iter(node.values()))))


def truth(node, world):
    """Two-valued semantics only. No missing data or engine calls here."""
    if isinstance(node, list):
        return world[node[2]] == (1 if node[1] == "eq" else 0)
    op, args = next(iter(node.items()))
    if op == "all":
        return all(truth(child, world) for child in args)
    if op == "any":
        return any(truth(child, world) for child in args)
    condition, yes, no = args
    return truth(yes if truth(condition, world) else no, world)


def reference(rule, known, missing):
    worlds = []
    for bits in product((0, 1), repeat=len(missing)):
        world = {**known, **dict(zip(missing, bits))}
        worlds.append((world, truth(rule, world)))
    outcomes = {answer for _, answer in worlds}
    if len(outcomes) == 1:
        return ("clear" if True in outcomes else "violation"), set()
    relevant = set()
    for (a, first), (b, second) in combinations(worlds, 2):
        if first != second:
            changed = {key for key in missing if a[key] != b[key]}
            if len(changed) == 1:
                relevant.update(changed)
    return "unknown", relevant


def main():
    counts = Counter(
        unsound=0, **{"conservative (missed clear)": 0, "conservative (missed violation)": 0}
    )
    for rule in formulas():
        counts["formulas"] += 1
        keys = sorted(variables(rule))
        for values in product((0, 1, None), repeat=len(keys)):
            known = {k: v for k, v in zip(keys, values) if v is not None}
            missing = set(keys) - known.keys()
            expected, relevant = reference(rule, known, missing)
            result = evaluate(rule, {"one": 1, **known})
            actual, requested = result["status"], set(result["next"])
            counts["cases"] += 1
            counts["complete cases"] += not missing
            unsound = actual != expected and actual != "unknown"
            complete_mismatch = not missing and actual != expected
            if unsound:
                counts["unsound"] += 1
            elif actual == expected:
                counts[f"exact {expected}"] += 1
            else:
                counts[f"conservative (missed {expected})"] += 1
            counts["complete mismatches"] += complete_mismatch
            counts["next omissions"] += bool(relevant - requested)
            counts["next nonmissing"] += bool(requested - missing)
            counts["next extras"] += bool((requested & missing) - relevant)
            if actual != expected or requested != relevant:
                if not counts["failures"]:
                    print("First failure:", rule, known, "expected", expected, relevant)
                    print("Got:", result)
                counts["failures"] += 1

    for name in sorted(counts):
        print(f"{name}: {counts[name]:,}")
    if counts["failures"] or (counts["formulas"], counts["cases"]) != (38_304, 709_344):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
