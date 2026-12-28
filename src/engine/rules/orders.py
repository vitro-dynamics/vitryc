"""Exact opt-in policy semantics over nonnegative integers (up to six fields)."""

from operator import eq, ne, lt, le

from typing import Any, Union
from vitryc.adapters import _int
from .policy import _leaves, evaluate_observed

OPS = {"eq": eq, "ne": ne, "lt": lt, "le": le}


def _orders(blocks, remaining):
    """Insert each free field into an existing tie or a new ordered block exactly once."""
    if not remaining:
        yield blocks
        return
    key, *tail = remaining
    for i, block in enumerate(blocks):
        yield from _orders(blocks[:i] + [block + [key]] + blocks[i + 1 :], tail)
    for i in range(len(blocks) + 1):
        yield from _orders(blocks[:i] + [[key]] + blocks[i:], tail)


def _assignment(blocks, known):
    # The least legal realization leaves the most room before the next fixed anchor.
    values = {}
    minimum = 0
    for group in blocks:
        value = known.get(group[0], minimum)
        if value < minimum:
            return None
        for key in group:
            values[key] = value
        minimum = value + 1
    return values


def _holds(node, values):
    if isinstance(node, list):
        _, op, a, b = node
        return OPS[op](values[a], values[b])
    kind, parts = next(iter(node.items()))
    if kind == "if":
        return _holds(parts[1] if _holds(parts[0], values) else parts[2], values)
    return (all if kind == "all" else any)(_holds(p, values) for p in parts)


def evaluate_order(
    rules: Union[list[Any], dict[str, Any]], evidence: dict[str, int]
) -> dict[str, Any]:
    """Every completion, none, or both. Never silently change recorded graph semantics."""
    audit = evaluate_observed(rules, evidence)
    tree = rules if isinstance(rules, dict) else {"all": rules}
    keys: set[str] = set()
    for _, op, a, b in _leaves(tree):
        if op not in OPS:
            raise ValueError("Use only eq, ne, lt or le in integer-order-v1")
        keys.update((a, b))
    if len(keys) > 6:
        raise ValueError("integer-order-v1 supports at most six fields")
    anchors: dict[int, list[str]] = {}
    for k, v in evidence.items():
        if _int(v).bit_length() > 256:
            raise ValueError("Use anchors of at most 256 bits")
        anchors.setdefault(v, []).append(k)
    blocks = [sorted(anchors[v]) for v in sorted(anchors)]
    missing = sorted(keys - evidence.keys())
    witnesses: dict[str, dict[str, int]] = {}
    for order in _orders(blocks, missing):
        world = _assignment(order, evidence)
        if world is None:
            continue
        status = "clear" if _holds(tree, world) else "violation"
        witnesses.setdefault(status, {k: world[k] for k in missing})
        if len(witnesses) == 2:
            break
    if not witnesses:
        raise ValueError("No feasible completion")
    status = "unknown" if len(witnesses) == 2 else next(iter(witnesses))
    return dict(
        profile="integer-order-v1",
        status=status,
        observed_status=audit["status"],
        next=missing if status == "unknown" else [],
        witnesses=witnesses,
    )
