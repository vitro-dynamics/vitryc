"""Trace a reported business effect backwards through explicit, scoped references."""

from collections import defaultdict
from itertools import product

from vitryc.adapters import _fields, _id, _int

# Sources are a lab configuration, never an authority rank taken from an event.
SOURCES = {
    "grant": ("approval",),
    "delegate": ("coordinator",),
    "action": ("executor",),
    "effect": ("destination", "replica"),
}
COMMON = ("id", "scope", "kind", "source", "at")
GRANT = ("issuer", "subject", "actions", "target", "until")
PAYLOAD = {
    "grant": GRANT,
    "delegate": (*GRANT, "parent"),
    "action": ("parent", "actor", "action", "target"),
    "effect": ("parent", "action", "target"),
}


def _index(document):
    _fields(document, "claim", "records")
    claim, records = document["claim"], document["records"]
    _fields(claim, "scope", "effect", "issuer", "action", "target")
    for value in claim.values():
        _id(value)
    if not isinstance(records, list) or len(records) > 256:
        raise ValueError("Use an array of up to 256 records")
    groups = defaultdict(list)
    ignored = 0
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Expected an event object")
        kind = _id(row.get("kind"))
        if kind not in SOURCES:
            raise ValueError("Unknown event kind")
        _fields(row, *COMMON, *PAYLOAD[kind])
        if row["scope"] != claim["scope"] or row["source"] not in SOURCES[kind]:
            ignored += 1
            continue
        for key, value in row.items():
            if key in ("until", "at"):
                _int(value)
            elif key == "actions":
                if not isinstance(value, list):
                    raise ValueError("Expected a list of actions")
                for action in value:
                    _id(action)
            else:
                _id(value)
        # Identical deliveries, including independent copies, count as one event.
        payload = {k: v for k, v in row.items() if k != "source"}
        if "actions" in payload:
            payload["actions"] = sorted(set(payload["actions"]))
        if payload not in groups[row["id"]]:
            groups[row["id"]].append(payload)
    return claim, groups, ignored


def _trace(claim, groups, ignored):
    path, broken, seen = [], [], set()
    missing = conflict = None
    current = claim["effect"]
    child = execution = None
    while True:
        if current in seen:
            broken.append(f"{current}: cyclic parent reference")
            break
        seen.add(current)
        copies = groups.get(current, ())
        if not copies:
            missing = current
            break
        if len(copies) > 1:
            conflict = current
            break
        row = copies[0]
        path.append(row)
        kind = row["kind"]
        expected = (
            ("effect",)
            if child is None
            else (("action",) if child["kind"] == "effect" else ("grant", "delegate"))
        )
        if kind not in expected:
            broken.append(f"{current}: wrong parent kind, expected {' or '.join(expected)}")
            break
        if row["target"] != claim["target"]:
            broken.append(f"{current}: wrong target")
        if child and child["at"] < row["at"]:
            broken.append(f"{current}: parent recorded after child")
        if kind in ("action", "effect"):
            if row["action"] != claim["action"]:
                broken.append(f"{current}: action does not match claim")
            if kind == "action":
                execution = row["at"]
        else:
            actor = child["actor"] if child["kind"] == "action" else child["issuer"]
            if row["subject"] != actor:
                broken.append(f"{child['id']}: actor not authorized by {current}")
            required = [child["action"]] if child["kind"] == "action" else child["actions"]
            if not set(required).issubset(row["actions"]):
                broken.append(f"{child['id']}: action outside the scope of {current}")
            if not row["at"] <= execution < row["until"]:
                broken.append(f"{current}: grant not valid at execution")
            if child["kind"] == "delegate" and child["until"] > row["until"]:
                broken.append(f"{child['id']}: grant outlives parent {current}")
            if kind == "grant":
                if row["issuer"] != claim["issuer"]:
                    broken.append(f"{current}: unexpected root issuer")
                break
        child, current = row, row["parent"]
    return {
        "status": "violation" if broken else "unknown" if missing or conflict else "clear",
        "path": list(reversed(path)),
        "violations": broken,
        "missing": missing,
        "conflict": conflict,
        "ignored": ignored,
    }


def trace(document):
    return _trace(*_index(document))


def alternatives(document):
    """Examine reported alternatives without silently selecting an authoritative copy."""
    claim, groups, ignored = _index(document)
    keys = sorted(k for k, copies in groups.items() if len(copies) > 1)
    count = 1
    for key in keys:
        count *= len(groups[key])
        if count > 64:
            raise ValueError("At most 64 combinations in the conflict experiment")
    cases = []
    for variant in product(*(groups[k] for k in keys)):
        selected = {k: [v] for k, v in zip(keys, variant)}
        cases.append(_trace(claim, {**groups, **selected}, ignored)["status"])
    return {
        "original": _trace(claim, groups, ignored),
        "conflicting_ids": keys,
        "possible_statuses": sorted(set(cases)),
        "combinations": count,
    }
