"""Project verified trust records into playback; never grant or execute a permit."""

import re

from vitryc.authorization import guard
from vitryc.journal import history
from vitryc.adapters import _id, _int


def _check(expected):
    return {
        "known": {"expected": expected},
        "rules": [[f"Must be {expected}", "eq", "observed", "expected"]],
    }


def project(decision_id, decision, events):
    """Use observation order, not second-resolution timestamps, for replay cuts."""
    if not isinstance(decision_id, str) or not re.fullmatch("[0-9a-f]{32}", decision_id):
        raise ValueError("Expected a trust decision ID")
    if decision not in ("permit", "deny", "hold", "spent"):
        raise ValueError("Unknown trust decision")
    if not events or events[0]["kind"] != "decision":
        raise ValueError("History must start with the decision")

    doc = {
        "run": "trust:" + decision_id,
        "engine": "dag-v1",
        "model": "trust-v1",
        "policies": {
            "completion": _check("permit"),
            "identity": _check("yes"),
            "approval": _check("yes"),
            "execution": _check("simulated"),
            "outcome": _check("success"),
        },
        "events": [],
    }

    def observe(key, value, requires=(), links=()):
        doc["events"].append(
            dict(
                id=key,
                at=0,
                seen=step,
                agent=key,
                policy=key,
                requires=list(requires),
                links=list(links),
                facts={} if value is None else {"observed": value},
            )
        )

    frames = []
    identity, approval = events[0]["identity"], events[0]["approval"]
    executed = corrected = False
    outcome, effect = "unknown", None
    for step, event in enumerate(events, 1):
        kind, at = event["kind"], _int(event["at"])
        if frames and at < frames[-1]["at"]:
            raise ValueError("Trust journal time moved backwards")
        if step == 1:
            for role in guard.ROLES:
                state = event[role]
                observe(role, state if state in ("yes", "no") else None)
            # A held request was not adjudicated; its witnesses are context only.
            if decision == "hold":
                observe("completion", None, links=guard.ROLES)
            else:
                observe("completion", decision, (*guard.ROLES, "execution", "outcome"))
            detail = f"Original decision: {decision}. Identity: {identity}. Approval: {approval}."
        elif decision != "permit":
            raise ValueError("Only a permit can have subsequent events")
        elif kind == "execution" and not executed and not corrected:
            executed = True
            observe("execution", "simulated")
            detail = "Execution simulated; awaiting independent outcome."
        elif kind == "outcome" and executed:
            if effect is not None and event["effect_id"] != effect:
                raise ValueError("Outcome revision must refer to the same effect")
            effect, outcome = _id(event["effect_id"]), event["outcome"]
            if outcome not in ("success", "failure"):
                raise ValueError("Invalid effect outcome")
            observe("outcome", outcome)
            detail = f"Effect {effect}: {outcome}."
        elif kind == "correction" and not corrected and event["approval"] == "no":
            corrected, approval = True, "no"
            observe("approval", approval)
            detail = "Approval corrected to no; original permit unchanged."
        else:
            raise ValueError("Invalid trust event or ordering")

        view = history.snapshot(doc, "completion", 0, step)
        frames.append(
            {
                "step": step,
                "at": at,
                "kind": kind,
                "authorization": guard.conclusion(identity, approval),
                "execution": "simulated" if executed else "pending",
                "outcome": outcome,
                "status": view["status"],
                "detail": detail,
                "delta": history.compare(doc, "completion", 0, step - 1, step),
            }
        )
    return {"frames": frames, "graph": doc}
