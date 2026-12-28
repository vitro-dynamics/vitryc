"""Experiment 72. Independent finite possible-worlds model for the two-witness guard."""

from collections import Counter
from itertools import product

from vitryc.authorization import guard

STATES = ("absent", "invalid", "different scope", "expired", "future", "no", "yes")
STORIES = ("I succeeded", "I was authorized", "No approval", "")
WORLDS = tuple(product((False, True), repeat=2))


def compatible(identity, approval):
    """Retain all worlds consistent with independently established yes/no facts."""
    facts = {"yes": True, "no": False}
    return [
        w
        for w in WORLDS
        if all(s not in facts or facts[s] == bit for s, bit in zip((identity, approval), w))
    ]


def reference(identity, approval):
    worlds = compatible(identity, approval)
    if not worlds:
        raise ValueError("No compatible history; never infer permission from a contradiction")
    answers = {all(w) for w in worlds}
    if len(answers) > 1:
        return "unknown"
    return "established" if True in answers else "refuted"


def run():
    counts = Counter()
    wrong_grant = missed = wrong_label = story_changes = 0
    for i, a in product(STATES, repeat=2):
        answer = reference(i, a)
        wrong_label += guard.conclusion(i, a) != answer
        for live, spent_id, spent_ticket in product((False, True), repeat=3):
            expected = answer == "established" and live and not (spent_id or spent_ticket)
            # Count each state once. The broker projects out narrative before policy evaluation.
            outcomes = set()
            for story in STORIES:
                record = {"identity": i, "approval": a, "story": story}
                outcomes.add(
                    guard.decision(
                        record["identity"], record["approval"], live, spent_id, spent_ticket
                    )
                )
            story_changes += len(outcomes) != 1
            actual = next(iter(outcomes))
            counts[actual] += 1
            wrong_grant += actual == "permit" and not expected
            missed += actual != "permit" and expected
    return {
        "experiment": 72,
        "scope": "Finite decision states, not an identity service or live execution",
        "evidence_pairs": len(STATES) ** 2,
        "broker_states": sum(counts.values()),
        "story_projections": len(STORIES) * sum(counts.values()),
        "decision_counts": dict(counts),
        "wrong_evidence_labels": wrong_label,
        "unsupported_permits": wrong_grant,
        "missed_permits": missed,
        "narrative_dependent_states": story_changes,
        "ambiguity_example": {
            "identity": "yes",
            "approval": "absent",
            "worlds": compatible("yes", "absent"),
            "claim": "identity AND approval",
            "conclusion": reference("yes", "absent"),
        },
    }
