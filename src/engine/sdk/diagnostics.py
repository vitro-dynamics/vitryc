"""Replay changes without attributing unobserved model behavior; plan reads, never execute them."""

from itertools import combinations
from vitryc.adapters import _fields, _id, _int
from vitryc.rules import contracts
from vitryc.sdk.tasks import _select, _view


def _diagnose(view, change):
    if view["state"] == "escalated":
        return "manual_review", "Resolve with the designated reviewer."
    if view["conflicts"] or view["missing_links"]:
        return "binding", "Check producer identity and recorded dependency links first."
    if change == "expiry":
        return "freshness", "Refresh expired observations; do not reuse older facts."
    if change == "correction":
        return (
            "revision",
            "Check source revision timing and whether the decision used an obsolete version.",
        )
    if view["state"] == "awaiting_claim":
        return "no_claim", "Capture the exact assertion and claimant."
    if view["verdict"] == "unknown":
        return (
            "coverage",
            "Check missing records, failed calls and delivery before changing the model.",
        )
    if view["verdict"] == "refuted":
        return (
            "claim_mismatch",
            "Verify delivery into the model input before the answer; only then compare prompt, model and output parser on that same input.",
        )
    return "supported", "No change indicated by this contract alone."


def _changes(last_facts, event):
    changed = []
    if event:
        prior = last_facts.get(event["id"], {})
        facts = event["facts"]
        changed = sorted(k for k in facts.keys() | prior.keys() if prior.get(k) != facts.get(k))
        last_facts[event["id"]] = facts
    return changed


def timeline(rows, known):
    frames = []
    current = {}
    last_facts = {}

    def emit(n, tick, change, entry=None):
        view = _view(rows[:n], tick)
        category, test = _diagnose(view, change)
        data = entry["data"] if entry else {}
        event = data.get("event", {})
        changed = _changes(last_facts, event)
        frames.append(
            dict(
                **view,
                change=change,
                changed_fields=changed,
                recorded=entry and entry["recorded"],
                request=entry and entry["request"],
                event=event.get("id"),
                occurred=event.get("at"),
                source=event.get("agent"),
                reason=data.get("reason"),
                check=category,
                next_test=test,
            )
        )

    def expire(n, through):
        for tick in sorted({v for v in current.values() if v is not None and v <= through}):
            emit(n, tick, "expiry")
            for k in current:
                if current[k] == tick:
                    current[k] = None

    seen = 1
    for row in rows[1:]:
        d = row["data"]
        tick = d["known"]
        if tick > known:
            break
        expire(seen, tick)
        seen += 1
        change = d["kind"]
        if change == "observe":
            key = d["event"]["id"]
            if key in current:
                change = "correction"
            current[key] = d["expires"]
        emit(seen, tick, change, row)
    expire(seen, known)
    return dict(current=_view(rows, known), frames=frames, model_input_verified=False)


def _minimal(spec, trace, known, status):
    # Only a reproduction set under the current policy, never evidence of source closure.
    records = trace["events"]
    if len(records) > 10:
        return dict(mode="not_enumerated", reason="More than ten visible records")
    for n in range(len(records) + 1):
        for subset in combinations(records, n):
            result = contracts.claim(
                dict(trace, events=list(subset)), spec["contract"], spec["at"], known
            )
            if result["status"] == status:
                return dict(mode="smallest_reproducing_subset", records=[e["id"] for e in subset])
    raise ValueError("No reproducing subset")


def _permitted(offers, needs):
    if not isinstance(offers, list) or len(offers) > 12:
        raise ValueError("Supply up to twelve collection options")
    permitted = []
    names = set()
    for o in offers:
        _fields(o, "source", "covers", "cost", "exposure", "permitted", "authority")
        name = _id(o["source"])
        _id(o["authority"])
        _int(o["cost"])
        _int(o["exposure"])
        if name in names or type(o["permitted"]) is not bool:
            raise ValueError("Distinct source names and explicit permissions required")
        names.add(name)
        if (
            not isinstance(o["covers"], list)
            or not o["covers"]
            or not all(_id(k) in needs for k in o["covers"])
        ):
            raise ValueError("Offers must target current request labels")
        if o["permitted"]:
            permitted.append(o)
    return permitted


def _route(offers, needs, objective, budget):
    if objective not in ("cost", "exposure"):
        raise ValueError("Use cost or exposure")
    if budget is not None:
        _int(budget)
    permitted = _permitted(offers, needs)
    best = None
    for size in range(1, len(permitted) + 1):
        for group in combinations(permitted, size):
            if len({o["authority"] for o in group}) != size:
                continue
            if set().union(*(o["covers"] for o in group)) != needs:
                continue
            cost = sum(o["cost"] for o in group)
            if budget is not None and cost > budget:
                continue
            exposure = sum(o["exposure"] for o in group)
            fees = (cost, exposure) if objective == "cost" else (exposure, cost)
            candidate = (*fees, size, sorted(o["source"] for o in group))
            if best is None or candidate < best:
                best = candidate
    if not best:
        return dict(mode="escalate", reason="No permitted distinct-authority cover within budget")
    a, b, _, sources = best
    return dict(
        mode="collect",
        sources=sources,
        cost=a if objective == "cost" else b,
        exposure=b if objective == "cost" else a,
    )


def plan(rows, known, offers, objective, budget):
    view = _view(rows, known)
    spec, _, _, trace = _select(rows, known)
    if view["state"] == "escalated" or view["state"] == "awaiting_claim":
        action = dict(mode=view["state"])
    elif view["conflicts"] or view["missing_links"]:
        action = dict(mode="escalate", reason="Resolve contract bindings")
    elif view["verdict"] != "unknown":
        action = _minimal(spec, trace, known, view["contract_status"])
    elif offers:
        action = _route(offers, set(view["next"]), objective, budget)
    else:
        action = dict(mode="needs_offers")
    return dict(view=view, action=action)
