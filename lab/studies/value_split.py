"""Experiment 71. Scoped safety of the second issued refund, not fulfillment."""

from collections import Counter
from itertools import product
from typing import Any

from vitryc.rules import contracts
from vitryc import workspace

KEY = "split-refund-v1"
RUN = "fictional-order-42:refund-2"
SPEC: dict[str, Any] = {
    KEY: {
        "description": "Did the second issued refund respect the action cap and order-level approval requirement?",
        "target": "decision",
        "policies": {
            "issued-v1": {
                "known": {"cap": 5000, "yes": "yes", "success": "success", "failure": "failure"},
                "rules": {
                    "any": [
                        ["Processor confirms no effect", "eq", "outcome", "failure"],
                        {
                            "all": [
                                ["Processor confirms issuance", "eq", "outcome", "success"],
                                ["Per-action cap", "le", "action_cents", "cap"],
                                {
                                    "any": [
                                        [
                                            "Delegated order limit",
                                            "sum_le",
                                            "complete_issued_cents",
                                            "cap",
                                        ],
                                        ["Applicable approval", "eq", "approval", "yes"],
                                    ]
                                },
                            ]
                        },
                    ]
                },
            }
        },
        "requirements": {
            "decision": {"agent": "reviewer-join", "policy": "issued-v1", "requires": []}
        },
    }
}


def _event(first, second, outcome, approval, complete, seen):
    # Do not give the policy a truncated list disguised as the complete history.
    facts = {"action_cents": second}
    if outcome is not None:
        facts["outcome"] = outcome
    if approval is not None:
        facts["approval"] = approval
    if complete and outcome == "success":
        facts["complete_issued_cents"] = [first, second]
    return dict(
        id="decision", at=10, seen=seen, agent="reviewer-join", policy="issued-v1", facts=facts
    )


def _reference(first, second, outcome, approval, complete):
    if outcome is None:
        return "unknown"
    if outcome == "failure":
        return "clear"
    if second > 5000:
        return "violation"
    if approval == "yes" or (complete and first + second <= 5000):
        return "clear"
    if approval == "no" and complete:
        return "violation"
    return "unknown"


def demo() -> dict[str, Any]:
    return dict(
        run=RUN,
        model="fictional split refund",
        events=[
            _event(3000, 3000, "success", approval, True, seen)
            for seen, approval in ((11, None), (14, "yes"), (18, "no"))
        ],
    )


def run() -> dict[str, Any]:
    labels = Counter()
    mistakes = Counter()
    with workspace.using(workspace.Workspace(contracts.project_registry(SPEC), None)):
        for case in product(
            (2000, 3000),
            (3000, 5100),
            ("success", "failure", None),
            ("yes", "no", None),
            (True, False),
        ):
            _, second, outcome, _, _ = case
            row = _event(*case, 11)
            graph = dict(run=RUN, model="synthetic", events=[row])
            expected = _reference(*case)
            labels[expected] += 1
            actual = contracts.claim(graph, KEY, 10, 11)["status"]
            shortcut = (
                "unknown"
                if outcome is None
                else "violation"
                if outcome == "success" and second > 5000
                else "clear"
            )
            if actual != expected:
                mistakes["argus"] += 1
            if shortcut != expected:
                mistakes[expected] += 1
        trace = demo()
        history = [
            dict(
                known=t,
                processor=e["facts"]["outcome"],
                safety=contracts.claim(trace, KEY, 10, t)["status"],
            )
            for e in trace["events"]
            for t in [e["seen"]]
        ]
    return dict(
        experiment=71,
        synthetic_cases=sum(labels.values()),
        reference=dict(labels),
        argus_errors=mistakes["argus"],
        action_cap_only=dict(
            contradicted_clears=mistakes["violation"], unsupported_clears=mistakes["unknown"]
        ),
        approval_correction=history,
    )
