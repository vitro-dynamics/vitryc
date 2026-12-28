"""Compile a read plan from the visible, required portion of a history, never later versions."""

from copy import deepcopy
import json

from vitryc.adapters import _fields, _id
from vitryc.journal.history import snapshot, validate
from vitryc.rules.strategy import _finding, compile_plan


def _namespace(node, prefix):
    if isinstance(node, dict):
        return {op: [_namespace(v, prefix) for v in parts] for op, parts in node.items()}
    label, op, left, right = node
    return [prefix + label, op, prefix + left, prefix + right]


def suggest(doc, target, at, known, offers, objective="cost", exact=False):
    view = snapshot(doc, target, at, known)
    current = _finding(view["status"], exact)
    if view["status"] != "unknown":
        return {**current, "stop": "decided"}
    if view.get("missing_links") or view.get("conflicts"):
        return {**current, "stop": "resolve contract bindings first", "requests": view["next"]}
    if view["missing"]:
        return {
            **current,
            "stop": "missing records must be supplied first",
            "records": view["missing"],
        }
    if not isinstance(offers, list):
        raise ValueError("Use a list of offered observations")
    available = {}
    for offer in offers:
        _fields(offer, "event", "field", "choices", "cost", "exposure", "permitted")
        key = (_id(offer["event"]), _id(offer["field"]))
        if key in available or type(offer["permitted"]) is not bool:
            raise ValueError("Use one offer per field and a boolean permission")
        available[key] = offer
    rules, facts, sources, permitted, lookup, gaps = [], {}, {}, [], {}, []
    pending = set(view["pending"])
    for i, row in enumerate(view["events"]):
        if row["id"] not in pending:
            continue
        p = doc["policies"][row["policy"]]
        prefix = f"n{i}."
        tree = p["rules"] if isinstance(p["rules"], dict) else {"all": p["rules"]}
        rules.append(_namespace(tree, prefix))
        facts.update({prefix + k: v for k, v in {**p["known"], **row["facts"]}.items()})
        for field in row["local"]["next"]:
            key = (row["id"], field)
            if key not in available:
                gaps.append(list(key))
                continue
            o = available[key]
            name = prefix + field
            lookup[name] = {"event": row["id"], "field": field}
            sources[name] = {k: o[k] for k in ("choices", "cost", "exposure")}
            if o["permitted"]:
                permitted.append(name)
    if (
        gaps
        or not 1 <= len(sources) <= 5
        or sum(len(e["local"]["checks"]) for e in view["events"] if e["id"] in pending) > 64
    ):
        return {**current, "stop": "outside finite planning model", "unmodeled": gaps}
    plan = compile_plan(
        {"rules": {"all": rules}, "known": facts, "sources": sources, "permitted": permitted},
        objective,
        exact=exact,
    )
    first = plan["tree"].get("read")
    return {
        **(current if first else plan["tree"]),
        "next": lookup.get(first),
        "keys": {k: lookup[k] for k in permitted},
        "plan": plan,
    }


def acquire(doc, target, at, offers, reader, objective="cost", exact=False):
    """Append fresh, simulated responses at successive ticks, never rewriting old evidence.

    reader(run, event, field) returns (outcome, value). The caller owns authorization and
    source binding. The lab does not run any command or callback from input JSON.
    """
    updated = deepcopy(doc)
    seen = max(r["seen"] for r in doc["events"])
    log = []
    while True:
        result = suggest(updated, target, at, seen, offers, objective, exact=exact)
        action = result.get("next")
        if not action:
            break
        node, field = action["event"], action["field"]
        options = result["plan"]["choices"][result["plan"]["tree"]["read"]]
        outcome, value = reader(updated["run"], node, field)
        if outcome == "complete" and not any(json.dumps(value) == json.dumps(v) for v in options):
            outcome = "outside_model"
        log.append({**action, "outcome": outcome})
        if outcome != "complete":
            break
        previous = next(e for e in snapshot(updated, target, at, seen)["events"] if e["id"] == node)
        seen += 1
        row = {k: v for k, v in previous.items() if k not in ("required", "local")}
        updated["events"].append({**row, "seen": seen, "facts": {**row["facts"], field: value}})
        validate(updated)
    fields = ("status", "observed_status", "basis") if exact else ("status",)
    return {**{k: result[k] for k in fields}, "reads": log, "doc": updated}
