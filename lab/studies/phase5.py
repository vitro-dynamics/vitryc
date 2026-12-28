"""Experiments 45–54: graph investigation with event and knowledge cutoffs."""

from collections import Counter
from copy import deepcopy
from itertools import combinations, permutations

from vitryc.journal.history import snapshot, timeline, _walk
from vitryc.journal.independent_activity import trials


def contract_demo():
    from vitryc.rules.contracts import bind

    return bind({**refund(), "run": "refund-104:contract-v1"}, "refund-v1")


def refund():
    def event(key, agent, at, seen, requires=(), links=(), value="yes"):
        return dict(
            id=key,
            agent=agent,
            at=at,
            seen=seen,
            requires=list(requires),
            links=list(links),
            policy="gate-v1",
            facts={"passed": value},
        )

    return {
        "run": "refund-104",
        "engine": "dag-v1",
        "model": "synthetic-router-v1",
        "policies": {
            "gate-v1": {
                "rules": [["Gate passed", "eq", "passed", "required"]],
                "known": {"required": "yes"},
            },
            "ledger-v1": {
                "rules": [["Within original charge", "sum_le", "refunds", "charged"]],
                "known": {"charged": 10000},
            },
        },
        "events": [
            event("request", "Support", 10, 10),
            {
                **event("ledger", "Accounting", 20, 21, ["request"]),
                "policy": "ledger-v1",
                "facts": {"refunds": [3000, 6000]},
            },
            event("tag", "Analytics", 22, 23, links=["request"], value="no"),
            event("submit", "Refund worker", 30, 31, ["review", "ledger"], ["tag"]),
            event("settle", "Processor", 40, 42, ["submit"]),
            event("notify", "Customer care", 41, 43, ["submit"]),
            event("review", "Approver", 20, 50, ["request"]),
            event("review", "Approver", 20, 70, ["request"], value="no"),
        ],
    }


def graph():
    return snapshot(refund(), "settle", 41, 70)


def dependency():
    doc = refund()
    actual = snapshot(doc, "settle", 41, 50)
    submit = next(r for r in doc["events"] if r["id"] == "submit")
    submit["requires"].append(submit["links"].pop())
    changed = snapshot(doc, "settle", 41, 50)
    return {
        "recorded": actual["status"],
        "hypothetical_if_context_were_required": changed["status"],
        "limit": "An explicit edge is an input assertion, not proof of causation.",
    }


def departure():
    rows = timeline(refund(), "settle", 41)
    return {
        "earliest_observed_in_final_slice": graph()["earliest_observed"],
        "first_known_violation": next(r["seen"] for r in rows if r["failed"]),
        "history": rows,
    }


def impact():
    view = graph()
    return {key: view[key] for key in ("failed", "potentially_affected")} | {
        "context_only_local_failure": [
            r["id"]
            for r in view["events"]
            if not r["required"] and r["local"]["status"] == "violation"
        ],
        "limit": "Reachable downstream nodes, not established harm or attribution.",
    }


def incomplete():
    return [snapshot(refund(), "settle", 41, seen) for seen in (43, 50, 70)]


def alternatives():
    original = refund()
    original["events"] = [r for r in original["events"] if r["seen"] <= 43]
    results = {}
    for value in ("yes", "no"):
        branch = deepcopy(original)
        branch["events"].append(
            dict(
                id="review",
                agent="Approver",
                policy="gate-v1",
                at=20,
                seen=50,
                requires=["request"],
                links=[],
                facts={"passed": value},
            )
        )
        results[value] = snapshot(branch, "settle", 41, 50)["status"]
    return {
        "original": snapshot(original, "settle", 41, 43)["status"],
        "hypothetical_review_responses": results,
        "records_added_to_original": 0,
    }


def interventions():
    view = graph()
    required = {r["id"]: r["requires"] for r in view["events"]}
    # Synthetic hard gates: blocked nodes do not execute, no retries or alternate paths.
    paths = [_walk(k, required) for k in ("settle", "notify")]
    allowed = ["submit", "settle", "notify"]
    choices = [
        subset
        for n in range(1, len(allowed) + 1)
        for subset in combinations(allowed, n)
        if all(set(subset) & path for path in paths)
    ]
    return {
        "targets": ["settle", "notify"],
        "eligible_gates": allowed,
        "minimum_blocks": [list(c) for c in choices if len(c) == len(choices[0])],
        "assumption": "Every required edge is a hard gate. No alternate path, retries or recovery. No action taken.",
    }


def strategy_scale():
    rows = []
    for width in (1, 4, 16, 64):
        doc = refund()
        for i in range(width):
            doc["events"].append({**doc["events"][2], "id": f"context-{i}"})
        v = snapshot(doc, "settle", 41, 70)
        index = {r["id"]: r for r in v["events"]}
        visited = set()

        def fetch(key):
            if key not in visited:
                visited.add(key)
                for parent in index[key]["requires"]:
                    fetch(parent)

        fetch("settle")
        subset = {**doc, "events": [r for r in doc["events"] if r["id"] in visited]}
        rows.append(
            {
                "extra_context": width,
                "full_records": len(index),
                "indexed_records": len(visited),
                "full_status": v["status"],
                "indexed_status": snapshot(subset, "settle", 41, 70)["status"],
            }
        )
    return {
        "rows": rows,
        "limits": "Counts distinct visible records, excluding index construction, not provider calls or latency.",
    }


def concurrency():
    doc = refund()
    revised = dict(doc["events"][1], seen=69, facts={"refunds": [3000, 7001]})
    doc["events"].append(revised)
    # Permute delivery order of both same-time checks and both corrections.
    positions = (1, 6, 7, 8)
    results = Counter()
    for order in permutations(positions):
        copy = deepcopy(doc)
        for i, j in zip(positions, order):
            copy["events"][i] = doc["events"][j]
        result = snapshot(copy, "settle", 41, 70)
        results[",".join(result["earliest_observed"])] += 1
    return {
        "delivery_permutations": sum(results.values()),
        "earliest_tied_nodes": dict(results),
        "limit": "Deterministic order test, not a throughput or distributed clock benchmark.",
    }


def independent():
    rows = []
    for doc, target, at, seen, expected in trials():
        view = snapshot(doc, target, at, seen)
        rows.append(
            {
                "run": doc["run"],
                "target": target,
                "at": at,
                "seen": seen,
                "expected": expected,
                "actual": view["status"],
                "missing": view["missing"],
                "failed": view["failed"],
            }
        )
    return {
        "source": "Separate model-authored deterministic agents and labels, not production calls.",
        "mismatches": sum(r["expected"] != r["actual"] for r in rows),
        "counts": dict(Counter(r["actual"] for r in rows)),
        "trials": rows,
    }
