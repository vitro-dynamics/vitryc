"""Experiment 66: simulate earlier knowledge on a frozen multi-repository CI window."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from vitryc.rules import contracts
from vitryc.journal import history
from vitryc import workspace
from vitryc.adapters import document

SOURCES = ("primary", "companion")
RULES = {
    "pair-v1": {
        "description": "Do both checks report success for this selected head?",
        "target": "pair",
        "policies": {
            "pass-v1": {"known": {"ok": "yes"}, "rules": [["Success", "eq", "result", "ok"]]}
        },
        "requirements": {
            name: {
                "agent": name,
                "policy": "pass-v1",
                "requires": list(SOURCES) if name == "pair" else [],
            }
            for name in (*SOURCES, "pair")
        },
    }
}


def _latest(group):
    result = {}
    for run, head, attempt, created, updated, outcome in sorted(group["rows"]):
        start, end = (
            int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
            for s in (created, updated)
        )
        if end < start:
            raise ValueError("Record predates its creation")
        result[head] = (start, end, outcome)
    return result


def _label(records, cut):
    values = [r[2] if r and r[1] <= cut else None for r in records]
    if "failure" in values:
        return "violation"
    return "clear" if all(v == "success" for v in values) else "unknown"


def _graph(head, records):
    # All assertions concern the same immutable head, not their order of execution.
    # Hold occurrence fixed at zero; vary only knowledge. Pair is a structural AND.
    events = [
        dict(
            id="pair",
            agent="pair",
            policy="pass-v1",
            at=0,
            seen=0,
            requires=list(SOURCES),
            facts={"result": "yes"},
        )
    ]
    for name, record in zip(SOURCES, records):
        if record:
            result = {"success": "yes", "failure": "no"}.get(record[2])
            events.append(
                dict(
                    id=name,
                    agent=name,
                    policy="pass-v1",
                    at=0,
                    seen=record[1],
                    facts={"result": result} if result else {},
                )
            )
    return contracts.bind(
        dict(run=head, model="public CI visibility proxy", events=events), "pair-v1"
    )


def _panel(groups):
    anchors, others = map(_latest, groups)
    cases = []
    for head, primary in anchors.items():
        records = (primary, others.get(head))
        graph = _graph(head, records)
        cases.append((records, graph))
    panels = {}
    for minutes in (1, 5, 15):
        counts = Counter()
        transitions = Counter()
        for records, graph in cases:
            anchor, other = records
            cut = anchor[0] + 60 * minutes
            end = max([cut] + [r[1] for r in records if r])
            early, final = _label(records, cut), _label(records, end)
            delta = history.compare(graph, "pair", 0, cut, end)
            expected = sorted(k for k, r in zip(SOURCES, records) if r and r[1] > cut)
            transitions[f"{early}->{final}"] += 1
            counts["heads"] += 1
            counts["matched"] += int(other is not None)
            counts["matched_changed"] += int(other is not None and early != final)
            counts["missing_companion"] += int(other is None)
            counts["early_unknown"] += int(early == "unknown")
            counts["final_unknown"] += int(final == "unknown")
            counts["both_decided"] += int("unknown" not in (early, final))
            counts["one_pass_one_failure_final"] += int(
                {r[2] for r in records if r} == {"success", "failure"}
            )
            counts["latest_only_errors"] += int(early != final)
            counts["premature_clear"] += int(final == "clear" and early != "clear")
            counts["premature_violation"] += int(final == "violation" and early != "violation")
            counts["anchor_only_errors"] += int(_label([anchor], cut) != early)
            counts["anchor_only_false_clear"] += int(
                _label([anchor], cut) == "clear" and early != "clear"
            )
            counts["late_but_unchanged"] += int(bool(expected) and early == final)
            counts["argus_early_errors"] += int(delta["before"] != early)
            counts["argus_final_errors"] += int(delta["after"] != final)
            counts["argus_delta_errors"] += int(
                delta["added"] != expected or bool(delta["revised"])
            )
        panels[str(minutes)] = {**counts, "transitions": dict(sorted(transitions.items()))}
    return {"input_rows": [len(g["rows"]) for g in groups], "minutes": panels}


def run():
    raw = Path(__file__).with_name("actions66.json").read_bytes()
    with workspace.using(workspace.Workspace(contracts.project_registry(RULES), None)):
        results = {name: _panel(groups) for name, groups in document(raw)["repositories"].items()}
    checks = [v["minutes"]["5"] for v in results.values()]
    errors = sum(
        n
        for r in results.values()
        for row in r["minutes"].values()
        for k, n in row.items()
        if k.startswith("argus_")
    )
    total = sum(
        (Counter({k: n for k, n in row.items() if k != "transitions"}) for row in checks), Counter()
    )
    combined = {k: total[k] for k in checks[0] if k != "transitions"}
    return dict(
        experiment=66,
        scope="Simulated knowledge from updated_at, not actual decision or receipt times",
        sha256=sha256(raw).hexdigest(),
        repositories=results,
        combined_five_minutes=combined,
        continue_to_pilot=not errors
        and sum(bool(c["matched"]) and c["matched_changed"] * 10 >= c["matched"] for c in checks)
        >= 2,
    )
