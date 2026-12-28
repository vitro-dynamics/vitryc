"""Compare historical contract snapshots with an independent Node evaluator, offline."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess

from tools.assurance import graphs
from vitryc import workspace
from vitryc.rules import contracts

ROOT = Path(__file__).resolve().parents[1]
NODE = ROOT.parent / "portable/graph.mjs"
REPORT = ROOT / "reports/graph-89.json"
KEYS = ("status", "evidence_state", "missing", "missing_links", "conflicts", "failed", "pending")


def compact(value):
    return json.dumps(value, separators=(",", ":"))


def record(spec, trace, at, known):
    return dict(format="vitryc-graph-v1", spec=spec, trace=trace, at=at, known=known)


def node(lines):
    return subprocess.run(
        ["node", NODE], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=60
    )


def compare(counts, name, spec, cases):
    # Pass only raw spec, trace and clocks to Node, never a Python-selected version or label.
    registry = (
        {} if name in {"refund-v1", "dispatch-v1"} else contracts.project_registry({name: spec})
    )
    lines, expected = [], []
    with workspace.using(workspace.Workspace(registry, None)):
        for family, trace, at, known, want in cases:
            view = contracts.claim(trace, name, at, known)
            if view["status"] != want:
                raise AssertionError((family, trace, at, known, want, view))
            result = {key: view[key] for key in KEYS}
            result["passed"] = want == "clear"
            result["versions"] = {e["id"]: e["seen"] for e in view["events"]}
            expected.append((family, result))
            lines.append(compact(record(spec, trace, at, known)))
    proc = node(lines)
    outputs = proc.stdout.splitlines()
    if proc.returncode or len(outputs) != len(lines):
        raise AssertionError((name, proc.returncode, proc.stderr, len(lines), len(outputs)))
    for i, ((family, want), output) in enumerate(zip(expected, outputs)):
        got = json.loads(output)
        # Require true/false, not 1/0; object member order is not significant.
        if json.dumps(got, sort_keys=True) != json.dumps(want, sort_keys=True):
            raise AssertionError((family, lines[i], want, got))
        counts[family][want["status"]] += 1


def four_node(edges):
    for family, events, at, known in graphs.cases(edges):
        trace = dict(run="four-node", model="fixture", events=events)
        yield "v86/" + family, trace, at, known, graphs.reference(edges, events, at, known)


def examples(counts):
    def load(name):
        return json.loads((ROOT / "fixtures" / name).read_text(encoding="utf-8"))

    refund = load("refund-graph.json")
    spec = contracts.get("refund-v1")
    if refund.pop("policies") != spec["policies"] or refund.pop("engine") != "dag-v1":
        raise AssertionError("refund fixture no longer matches the built-in contract")
    cuts = [
        (39, 70, "unknown"),
        (41, 49, "unknown"),
        (41, 50, "clear"),
        (41, 69, "clear"),
        (41, 70, "violation"),
    ]
    compare(counts, "refund-v1", spec, [("refund-graph", refund, *cut) for cut in cuts])
    dispatch = load("dispatch.json")
    compare(
        counts,
        "dispatch-v1",
        contracts.get("dispatch-v1"),
        [
            ("dispatch", dispatch, 1, 4, "unknown"),
            ("dispatch", dispatch, 2, 3, "unknown"),
            ("dispatch", dispatch, 2, 4, "clear"),
        ],
    )
    # This planner example has no installed contract; declare its three required nodes explicitly.
    plan = load("graph-plan.json")
    doc = plan["doc"]
    spec = dict(
        description="Build with scope and test checks",
        target=plan["target"],
        policies=doc["policies"],
        requirements={
            event["id"]: {k: event[k] for k in ("agent", "policy", "requires")}
            for event in doc["events"]
        },
    )
    trace = {k: doc[k] for k in ("run", "model", "events")}
    compare(counts, "plan-v1", spec, [("graph-plan", trace, plan["at"], plan["known"], "unknown")])


def cutover(counts):
    path = ROOT / "fixtures/graph89/cutover.jsonl"
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text)
    trace, spec = doc["trace"], doc["spec"]
    if text != compact(record(spec, trace, 4, 5)) + "\n":
        raise AssertionError("Cutover example changed wire format or clocks")
    rows = trace["events"]
    action = rows[-1]
    planned = action["facts"]
    limit = 2**53 - 1

    def variant(want, **facts):
        event = dict(action, facts=facts)
        return "cutover", dict(trace, events=[*rows[:-1], event]), 4, 5, want

    compare(
        counts,
        "cutover-v1",
        spec,
        [
            ("cutover", trace, 4, 4, "unknown"),
            ("cutover", trace, 4, 5, "clear"),
            ("cutover", trace, 4, 6, "violation"),
            variant("clear", mode="emergency", approver="Cass", oncall="Cass"),
            variant("violation", mode="emergency", approver="Cass", oncall="Lee"),
            variant("unknown", **{k: v for k, v in planned.items() if k != "mode"}),
            variant("violation", **dict(planned, shards=[limit, 1], free=limit)),
            variant("clear", **dict(planned, shards=[limit - 1, 1], free=limit)),
        ],
    )


def domains():
    # family, prerequisite, action, policy, passing facts, failing facts
    yield (
        "deployment",
        "review",
        "deploy",
        dict(
            known={"author": "Ada", "env": "prod"},
            rules=[
                ["Independent", "ne", "reviewer", "author"],
                ["Environment", "eq", "scope", "env"],
            ],
        ),
        dict(reviewer="Lin", scope="prod"),
        dict(reviewer="Ada", scope="prod"),
    )
    yield (
        "test",
        "suite",
        "publish",
        dict(
            known={"zero": 0},
            rules={
                "any": [
                    ["No failures", "eq", "failed", "zero"],
                    ["Retry passed", "eq", "retry_failed", "zero"],
                ]
            },
        ),
        dict(failed=2, retry_failed=0),
        dict(failed=2, retry_failed=1),
    )
    yield (
        "logistics",
        "weigh",
        "load",
        dict(known={"capacity": 100}, rules=[["Within capacity", "sum_le", "weights", "capacity"]]),
        dict(weights=[40, 60]),
        dict(weights=[40, 61]),
    )
    yield (
        "migration",
        "replica",
        "cutover",
        dict(
            known={"limit": 3},
            rules={
                "all": [
                    ["Lag below limit", "lt", "lag", "limit"],
                    ["Rows copied", "le", "source", "copied"],
                ]
            },
        ),
        dict(lag=2, source=7, copied=7),
        dict(lag=3, source=7, copied=7),
    )
    yield (
        "infrastructure",
        "plan",
        "provision",
        dict(
            known={"regions": ["east", "west"], "allowed": ["read"], "private": "private"},
            rules={
                "if": [
                    ["Private network", "eq", "network", "private"],
                    ["Region approved", "in", "region", "regions"],
                    ["Permissions", "subset", "grants", "allowed"],
                ]
            },
        ),
        dict(region="east", grants=["read"]),
        dict(network="public", region="east", grants=["write"]),
    )


def workflow(family, parent, target, policy, good, bad):
    source = dict(agent=parent + " service", policy="check", requires=[])
    action = dict(agent=target + " worker", policy="result", requires=[parent])
    result = dict(known={"ok": "yes"}, rules=[["Completed", "eq", "done", "ok"]])
    spec = dict(
        description=family + " control",
        target=target,
        policies=dict(check=policy, result=result),
        requirements={parent: source, target: action},
    )
    start = dict(id=parent, **source, at=1, seen=2, facts=good)
    end = dict(id=target, **action, at=3, seen=3, facts={"done": "yes"})
    correction = dict(start, facts=bad, seen=5)

    def case(want, *events, at=3, known=5):
        return family, dict(run=family, model="fixture", events=list(events)), at, known, want

    cases = [
        case("clear", start, end),
        case("unknown", start, end, at=2),
        case("unknown", start, end, known=2),
        case("clear", correction, end, start, known=4),
        case("violation", correction, end, start),
        case("unknown", dict(start, facts={}), end),
        case("unknown", dict(start, agent="other", facts=bad), end),
        case("unknown", dict(start, facts=bad), dict(end, requires=[])),
        case("unknown", dict(start, facts=bad), dict(end, requires=[], links=[parent])),
        case("unknown", start, dict(end, policy="check", facts=bad)),
        case("unknown", start, dict(end, requires=[parent, "other"])),
        case("violation", dict(end, facts={"done": "no"})),
        case("violation", dict(start, at=4, seen=4), end, at=4),
    ]
    return spec, cases


def rejections():
    spec, cases = workflow(*next(domains()))
    _, trace, at, known, _ = cases[0]
    start, end = trace["events"]
    original = record(spec, trace, at, known)

    def rows(*events):
        return compact(dict(original, trace=dict(trace, events=events)))

    invalid = {
        "duplicate_key": compact(original).replace('"at":1', '"at":1,"at":1'),
        "wrong_version": compact(dict(original, format="other")),
        "unsafe_integer": compact(dict(original, known=2**53)),
        "negative_cut": compact(dict(original, at=-1)),
        "duplicate_version": rows(start, start),
        "hidden_identity_change": rows(start, dict(start, seen=99, agent="other")),
        "future_cycle": rows(dict(start, requires=[end["id"]], seen=99), end),
        "context_overlap": rows(start, dict(end, links=end["requires"])),
        "reversed_clock": rows(dict(start, seen=0)),
        "override": rows(dict(end, facts={"ok": "no"})),
        "wrong_type": rows(dict(end, facts={"done": 0})),
        "trace_policy": compact(dict(original, trace=dict(trace, policies={}))),
        "unbound_policy": rows(dict(start, policy="unknown")),
        "undeclared_root": compact(dict(original, spec=dict(spec, target="other"))),
        "contract_cycle": compact(original).replace('"requires":[]', '"requires":["deploy"]', 1),
        "invalid_even_when_missing": rows(dict(start, facts={"reviewer": False})),
        "unreferenced_fact": rows(dict(start, facts={"role": "manager"})),
        "unsupported_rule": compact(original).replace('"ne"', '"regex"'),
    }
    for label, line in invalid.items():
        proc = node([line])
        if proc.returncode != 2 or proc.stdout:
            raise AssertionError((label, proc.returncode, proc.stdout))
    return sorted(invalid)


def check():
    counts = defaultdict(Counter)
    for edges in graphs.graphs():
        compare(counts, graphs.CONTRACT, graphs.definition(edges), four_node(edges))
    if sum(sum(c.values()) for c in counts.values()) != 58428:
        raise AssertionError("v86 coverage changed")
    examples(counts)
    cutover(counts)
    for domain in domains():
        compare(counts, domain[0] + "-v1", *workflow(*domain))
    total = sum(counts.values(), Counter())
    return dict(
        profile="vitryc-graph-v1",
        cases=sum(total.values()),
        outcomes=total,
        by_family=counts,
        disagreements=0,
        wire_rejections=rejections(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="also compare the saved report")
    args = parser.parse_args()
    report = json.dumps(check(), indent=2, sort_keys=True) + "\n"
    if args.check and REPORT.read_text(encoding="utf-8") != report:
        raise SystemExit("Graph parity report changed")
    print(report, end="")
