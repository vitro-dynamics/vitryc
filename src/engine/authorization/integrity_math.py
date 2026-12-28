"""83: differential checks. Enumerate compatible Boolean worlds, not engine rules."""

from itertools import product
from collections import Counter

from vitryc.authorization import guard, integrity, trust_history

OPTIONS = {"established": (True,), "refuted": (False,), "unknown": (False, True)}


def _reference(values):
    answers = {all(world) for world in product(*(OPTIONS[value] for value in values))}
    return {
        frozenset({True}): "established",
        frozenset({False}): "refuted",
        frozenset({True, False}): "unknown",
    }[frozenset(answers)]


def run():
    states = ("absent", "invalid", "different scope", "expired", "future", "no", "yes")
    signs = {"yes": "established", "no": "refuted"}
    gate, contracts = Counter(), Counter()
    for i, a in product(states, repeat=2):
        expected = _reference([signs.get(k, "unknown") for k in (i, a)])
        gate["pairs"] += 1
        gate["wrong_labels"] += guard.conclusion(i, a) != expected
        for live, r, c in product((True, False), repeat=3):
            permitted = expected == "established" and live and not (r or c)
            actual = guard.decision(i, a, live, r, c)
            gate["states"] += 1
            gate["permit_disagreements"] += (actual == "permit") != permitted
            graph = trust_history.project(
                "0" * 32, actual, [dict(at=1, kind="decision", identity=i, approval=a)]
            )
            # Question: was this decision a permit AND executed AND successful?
            target = "unknown" if permitted else "violation"
            label = graph["frames"][0]["status"]
            gate["graph_conservative"] += label == "unknown" and target == "violation"
            gate["graph_false_definitive"] += label != "unknown" and label != target
    as_witness = {"established": "yes", "refuted": "no", "unknown": "absent"}
    for width in (6, 7):
        for values in product(OPTIONS, repeat=width):
            scope, permit, i, a, x, s, *unique = values
            auth = guard.conclusion(as_witness[i], as_witness[a])
            result = integrity.conjunction(
                [scope, permit, auth, x, s, *(unique or ["not_applicable"])]
            )
            expected = _reference(values)
            contracts["cases"] += 1
            contracts["wrong_definitive"] += result != "unknown" and result != expected
            contracts["missed_definitive"] += result == "unknown" and expected != "unknown"
            contracts["unsafe_if_unknown_passes"] += (
                "refuted" not in values and expected != "established"
            )
    special = [
        (["not_applicable"], "not_applicable"),
        ([], "not_applicable"),
        (["established", "inconsistent"], "inconsistent"),
        (["refuted", "inconsistent"], "inconsistent"),
    ]
    return dict(
        experiment=83,
        scope="Abstract decision states; not authentication, coverage or field incidence",
        guard=dict(gate),
        paired_conjunction=dict(contracts),
        boundary_errors=sum(integrity.conjunction(v) != e for v, e in special),
    )
