"""Read-only graph projections from a run-scoped, two-clock evidence journal."""

from collections import defaultdict
from graphlib import TopologicalSorter, CycleError
from typing import Any

from vitryc.rules import contracts
from vitryc.adapters import _fields, _id, _int
from vitryc.rules.policy import evaluate_observed as evaluate  # pinned dag-v1 and contract-v1 semantics


def validate(doc):
    bound = isinstance(doc, dict) and doc.get("engine") == "contract-v1"
    if bound:
        contracts.bind(doc, doc.get("contract"))
    else:
        _fields(doc, "run", "engine", "model", "policies", "events")
        if doc["engine"] != "dag-v1":
            raise ValueError("Unknown graph evaluator version")
    _id(doc["run"])
    _id(doc["model"])
    policies = doc["policies"]
    if not isinstance(policies, dict) or not 1 <= len(policies) <= 32:
        raise ValueError("Supply 1–32 pinned policies")
    for name, p in policies.items():
        _id(name)
        _fields(p, "known", "rules")
        evaluate(p["rules"], p["known"])
    minimum = 0 if bound else 1
    if not isinstance(doc["events"], list) or not minimum <= len(doc["events"]) <= 256:
        raise ValueError(f"Supply {minimum}–256 event versions")
    _validate_events(doc["events"], policies)
    return doc


def _validate_events(events: list[dict[str, Any]], policies: dict[str, Any]) -> None:
    identities: dict[str, dict[str, Any]] = {}
    versions: set[tuple[str, int]] = set()
    graph: dict[str, list[str]] = {}
    for row in events:
        _fields(row, "id", "at", "seen", "agent", "policy", "requires", "links", "facts")
        key = _id(row["id"])
        _id(row["agent"])
        if _int(row["seen"]) < _int(row["at"]):
            raise ValueError("Observation cannot precede occurrence")
        if (key, row["seen"]) in versions:
            raise ValueError("Ambiguous version: duplicate ID and observation time")
        versions.add((key, row["seen"]))
        if _id(row["policy"]) not in policies:
            raise ValueError("Unbound policy")
        p = policies[row["policy"]]
        if not isinstance(row["facts"], dict) or set(row["facts"]) & set(p["known"]):
            raise ValueError("Observed facts must not override policy constants")
        evaluate(p["rules"], {**p["known"], **row["facts"]})
        if not all(isinstance(row[k], list) for k in ("requires", "links")):
            raise ValueError("Use lists of dependency and context IDs")
        refs = [_id(v) for v in row["requires"] + row["links"]]
        if len(refs) != len(set(refs)) or key in refs:
            raise ValueError("Self-links, repeated or overlapping edges are invalid")
        identity = {k: v for k, v in row.items() if k not in ("seen", "facts")}
        if identities.setdefault(key, identity) != identity:
            raise ValueError("Only facts can be corrected within an event")
        graph[key] = row["requires"]
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("Required edges must be acyclic") from exc


def _walk(key, edges):
    stack, visited = [key], set()
    while stack:
        node = stack.pop()
        if node not in visited:
            visited.add(node)
            stack.extend(edges.get(node, ()))
    return visited


def _visible(doc: dict[str, Any], at: int, seen: int) -> dict[str, Any]:
    # Do not derive visible edges, versions, or first departures from the latest state.
    selected: dict[str, dict[str, Any]] = {}
    for row in doc["events"]:
        key = row["id"]
        if row["at"] <= at and row["seen"] <= seen:
            if key not in selected or selected[key]["seen"] < row["seen"]:
                selected[key] = row
    return selected


def _view(doc, target, at, seen):
    selected = _visible(doc, at, seen)
    ordered = sorted(selected, key=lambda k: (selected[k]["at"], k))
    parents = {k: v["requires"] for k, v in selected.items()}
    children = defaultdict(list)
    local = {}
    for k in ordered:
        row = selected[k]
        p = doc["policies"][row["policy"]]
        result = evaluate(p["rules"], {**p["known"], **row["facts"]})
        for parent in parents[k]:
            children[parent].append(k)
            if parent in selected and selected[parent]["at"] > row["at"]:
                result["checks"].append(
                    {
                        "check": f"Parent {parent} must not occur later",
                        "status": "violation",
                        "missing": [],
                    }
                )
                result.update(status="violation", next=[])
        local[k] = result
    details = {}
    if doc["engine"] == "contract-v1":
        spec = contracts.get(doc["contract"])
        if target not in spec["requirements"]:
            raise ValueError("Target is not defined by this contract")
        expected = {k: rule["requires"] for k, rule in spec["requirements"].items()}
        required = _walk(target, expected)
        missing_links, conflicts = contracts.gaps(spec, selected, required)
        details = {
            "contract": doc["contract"],
            "missing_links": missing_links,
            "conflicts": conflicts,
        }
    else:
        required = _walk(target, parents)
    missing = sorted(required - selected.keys())
    failed = [k for k in ordered if k in required and local[k]["status"] == "violation"]
    pending = [k for k in ordered if k in required and local[k]["status"] == "unknown"]
    first = [k for k in failed if selected[k]["at"] == selected[failed[0]]["at"]]
    exposed = set().union(*(_walk(k, children) - {k} for k in failed))
    status = "violation" if failed else "unknown" if missing or pending else "clear"
    if details:
        unresolved = missing or pending or missing_links
        # No accusation based on an orphan record, even when its local check failed.
        linked = _walk(target, parents)
        if conflicts or ((missing_links or failed) and not linked.intersection(failed)):
            status = "unknown"
        steps = [f"Reconcile {x}" for x in conflicts] + [f"Confirm {x}" for x in missing_links]
        steps.extend(f"Obtain {key}" for key in missing)
        steps.extend(f"Read {key}.{field}" for key in pending for field in local[key]["next"])
        details.update(
            evidence_state="inconsistent"
            if conflicts
            else "incomplete"
            if unresolved
            else "complete",
            next=steps if status == "unknown" else [],
        )
    return {
        **details,
        "run": doc["run"],
        "engine": doc["engine"],
        "model": doc["model"],
        "target": target,
        "at": at,
        "seen": seen,
        "status": status,
        "missing": missing,
        "pending": pending,
        "failed": failed,
        "earliest_observed": first,
        "potentially_affected": sorted(exposed),
        "events": [{**selected[k], "required": k in required, "local": local[k]} for k in ordered],
    }


def snapshot(doc: dict[str, Any], target: str, at: int, seen: int) -> dict[str, Any]:
    return _view(validate(doc), _id(target), _int(at), _int(seen))


def timeline(doc, target, at):
    validate(doc)
    _id(target)
    _int(at)
    cuts = sorted({r["seen"] for r in doc["events"] if r["at"] <= at})
    rows = []
    for cut in cuts:
        v = _view(doc, target, at, cut)
        rows.append(
            {
                k: v[k]
                for k in (
                    "seen",
                    "status",
                    "missing",
                    "pending",
                    "failed",
                    "missing_links",
                    "conflicts",
                    "evidence_state",
                )
                if k in v
            }
        )
    return rows


def compare(doc, target, at, before, after):
    validate(doc)
    _id(target)
    if _int(before) > _int(after):
        raise ValueError("Before must not be later than after")
    old, new = (_view(doc, target, _int(at), seen) for seen in (before, after))
    # Every visible event counts, including context outside the target's ancestry.
    was, now = ({e["id"]: e["seen"] for e in v["events"]} for v in (old, new))
    return {
        "before": old["status"],
        "after": new["status"],
        "added": sorted(now.keys() - was.keys()),
        "revised": sorted(k for k in was if now[k] != was[k]),
    }
