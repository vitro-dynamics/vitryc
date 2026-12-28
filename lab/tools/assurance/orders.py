"""Check unbounded integer order semantics by finite representatives, not a numeric cutoff."""

from collections import Counter
from itertools import product
from random import Random

from tools.check_policy_numeric import formula, operands, truth
from vitryc.rules.policy import evaluate


def representatives(known, missing):
    # Preserve anchors, then take the first m+1 values of every open gap, including
    # the initial and final rays. One extra rank covers a pair differing in one field.
    anchors = sorted(set(known.values()))
    start = 0
    for stop in anchors:
        yield from range(start, min(stop, start + missing + 1))
        yield stop
        start = stop + 1
    yield from range(start, start + missing + 1)


def trials():
    lt = ["a<b", "lt", "a", "b"]
    le = ["b<=a", "le", "b", "a"]
    chain = {"all": [lt, ["b<c", "lt", "b", "c"]]}
    yield {"any": [lt, le]}, {}
    yield {"all": [lt, le]}, {}
    yield {"if": [chain, ["a<c", "lt", "a", "c"], {"any": [lt, le]}]}, {}
    yield {"all": [lt, ["b<c", "lt", "b", "c"], ["c<=a", "le", "c", "a"]]}, {}
    yield {"all": [lt]}, {"b": 0}
    yield {"all": [lt]}, {"a": 8, "b": 8}
    yield {"all": [lt]}, {"a": 2**53, "b": 2**53 + 1}
    yield chain, {"a": 2**53, "c": 2**53 + 1}
    trees = Random(834)
    anchors = Random(86)
    for _ in range(500):
        tree = formula(trees, trees.randint(6, 12))
        keys = sorted(operands(tree))
        for mask in range(1 << len(keys)):
            yield (
                tree,
                {
                    k: anchors.choice((0, 1, 2, 8, 9, 2**53, 2**53 + 1))
                    for i, k in enumerate(keys)
                    if mask & (1 << i)
                },
            )


def check(evaluator=evaluate):
    counts = Counter()
    examples = {}
    for tree, known in trials():
        missing = sorted(operands(tree) - known.keys())
        got = evaluator(tree, known)
        requested = got["next"]
        if not set(requested) <= set(missing):
            return dict(mismatch=dict(rules=tree, known=known, unexpected_request=requested))
        answers = {}
        possible = set()
        pool = tuple(representatives(known, len(missing)))
        for values in product(pool, repeat=len(missing)):
            world = {**known, **dict(zip(missing, values))}
            actual = truth(tree, world)
            counts["representatives_checked"] += 1
            possible.add(actual)
            if got["status"] != "unknown" and (got["status"] == "clear") != actual:
                return dict(
                    mismatch=dict(
                        rules=tree, known=known, world=world, truth=actual, verdict=got["status"]
                    )
                )
            if len(requested) < len(missing):
                key = tuple(world[k] for k in requested)
                if answers.setdefault(key, actual) != actual:
                    return dict(
                        mismatch=dict(
                            rules=tree, known=known, insufficient=requested, projection=key
                        )
                    )
            # A mixed truth set proves neither definitive answer works. Requesting
            # all remaining operands is sufficient by definition in this case.
            if len(possible) == 2 and len(requested) == len(missing):
                break
        if not possible:
            raise AssertionError("Empty integer domain")
        counts["inputs"] += 1
        if not missing:
            counts["complete"] += 1
        expected = (
            "unknown" if len(possible) > 1 else ("clear" if True in possible else "violation")
        )
        if expected == got["status"]:
            counts["exact_" + expected] += 1
        elif got["status"] == "unknown" and missing:
            counts["missed_" + expected] += 1
            examples.setdefault(expected, dict(rules=tree, known=known, actual="unknown"))
        else:
            return dict(
                mismatch=dict(rules=tree, known=known, expected=expected, actual=got["status"])
            )
    return dict(
        trees=500,
        fixed_controls=8,
        counts=dict(counts),
        conservative_examples=examples,
        wrong_definitive=0,
        insufficient_requests=0,
    )
