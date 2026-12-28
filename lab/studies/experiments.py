"""Lab simulations and a distinct original PoC archive replay (21p)."""

from collections import Counter, defaultdict
from functools import partial
from vitryc.rules import branching
from lab import bridge
from lab.studies import impact, phase4, phase5, phase6, pilot, transfer, measure
from vitryc.authorization import integrity_math
from vitryc.observation import runtime_math
from lab.studies import (
    value_history,
    value_refunds,
    value_cost,
    value_review,
    value_attempts,
    value_split,
)
from vitryc.authorization import trust
from dataclasses import asdict
import json
from lab.payments.adapters import parse
from lab.payments.core import verify
from lab.payments.scenarios import CASES, scenario
from lab.payments.planner import AUTH, DEST, PAGES, UNIT_COST, analyze, plan
from lab.payments.investigation_replay import Source, investigate, replay
from lab.payments.comparison import assignments, compare
from lab.payments.sensitivity import sensitivity


def lower_bound(rows, visible_fields):
    """Minimum binary mistakes within identical-observation groups, excluding unknowns."""
    groups = defaultdict(Counter)
    for record, label in rows:
        if label == "unknown":
            continue
        key = json.dumps([record[field] for field in visible_fields], sort_keys=True)
        groups[key][label] += 1
    return sum(min(group["clear"], group["violation"]) for group in groups.values())


def experiment21():
    rows = [(scenario(n, i), CASES[n - 1][1]) for i in range(8) for n in range(1, 9)]
    findings = [verify(parse(record)).status for record, _ in rows]
    return {
        "source": "8 synthetic proposals x 8 constructed histories; no model inference",
        "counts": dict(Counter(findings)),
        "mismatches": sum(got != label for got, (_, label) in zip(findings, rows)),
        "decidable": sum(label != "unknown" for _, label in rows),
        "minimum_forced_binary_errors": {
            "proposal": lower_bound(rows, ["proposal"]),
            "with_authorization": lower_bound(rows, ["proposal", "approval"]),
            "with_destination_too": lower_bound(rows, ["proposal", "approval", "destination"]),
        },
    }


def alternatives(n):
    """Convenience wrapper for worksheet users. The model only sees normalized evidence."""
    witnesses = analyze(parse(scenario(n)))["witnesses"]
    if not witnesses:
        raise ValueError("No ambiguous example for that number")
    return [witnesses["clear"], witnesses["violation"]]


def experiment22a():
    report = {}
    for n in range(7, len(CASES) + 1):
        examples = alternatives(n)
        report[f"A{n:02d}"] = {
            "original": asdict(verify(parse(scenario(n)))),
            "possible_completions": [asdict(verify(parse(r))) for r in examples],
            "witnesses": examples,
        }
    return report


def experiment22b():
    result = {}
    for n in range(7, len(CASES) + 1):
        analysis = analyze(parse(scenario(n)))
        result[f"A{n:02d}"] = {
            q: {
                "classification": data["classification"],
                "responses": [
                    {
                        "destination": b["evidence"]["destination"],
                        "approval": b["evidence"]["approval"],
                        "histories": b["histories"],
                        "status": b["finding"]["status"],
                    }
                    for b in data["responses"]
                ],
            }
            for q, data in analysis["queries"].items()
        }
    return result


def experiment22c():
    both = scenario(10)
    both["approval"] = None
    return {
        "assumptions": "Successful reads, uniform synthetic histories, relative cost units.",
        "A13": plan(parse(scenario(13))),
        "A13_without_destination": plan(parse(scenario(13)), allowed=(AUTH,)),
        "partial_no_approval_cheap_pages": plan(parse(both), {**UNIT_COST, AUTH: 10}),
        "partial_no_approval_cheap_authorization": plan(parse(both), {**UNIT_COST, PAGES: 10}),
    }


def experiment22d():
    scope = "test-account/INV-0101/window-1"
    initial = parse(scenario(13))
    result = {}
    for name, opts in [
        ("complete", {}),
        ("refused", {"permitted": ()}),
        ("timeout", {"failures": {DEST: "timeout"}}),
        ("partial", {"failures": {DEST: "partial"}}),
        ("conflict", {"failures": {DEST: "conflict"}}),
    ]:
        source = Source("synthetic-v1", scope, parse(scenario(1)), **opts)
        trace = investigate(initial, source, scope, (DEST, AUTH) if name == "complete" else (DEST,))
        result[name] = {"trace": trace, "replayed": replay(trace)}
    return result


def experiment22f():
    return {
        "status": "Protocol only; no human observations collected.",
        "command": "docker compose run --rm -T lab review --seed 42 > review-42.json",
        "primary": "Paired difference in decision seconds after records are shown, all trials.",
        "guardrails": "Report wrong clears, wrong violations, unsupported answers and unknowns separately.",
        "limitations": "Not end-to-end effort. Matched variants can cause recall. Use fresh cases before inference.",
        "example_assignment": [
            {"method": m, "invoice": case[1].proposal.invoice} for m, case in assignments(42)
        ],
    }


EXPERIMENTS = {
    "21": ("synthetic-21", experiment21),
    "21p": ("integrated-21p", bridge.panel_check),
    "22a": ("worksheet-22a", experiment22a),
    "22b": ("observations-22b", experiment22b),
    "22c": ("costs-22c", experiment22c),
    "22d": ("replay-22d", experiment22d),
    "22e": ("comparison-22e", compare),
    "22f": ("protocol-22f", experiment22f),
    "22g": ("ordering-22g", sensitivity),
    "22h": ("three-sources-22h", transfer.three_sources),
    "22i": ("failures-22i", transfer.failures),
    "22j": ("authority-22j", transfer.conflicts),
    "22k": ("repricing-22k", transfer.repricing),
    "22l": ("restrictions-22l", transfer.restrictions),
    "22m": ("overhead-22m", transfer.overhead),
    **{n: (f"domain-{n}", partial(transfer.example, n)) for n in transfer.PILOT},
    "29": ("reconstruction-29", impact.reconstruct),
    "30": ("revisions-30", impact.revisions),
    "31": ("minimization-31", impact.minimize),
    "32": ("strategies-32", impact.comparison),
    "33": ("effort-33", impact.effort),
    "34": ("scaling-34", impact.scaling),
    "35": ("inference-35", impact.inference),
    "36": ("inventory-36", transfer.inventory),
    "37": ("synthesis-37", phase4.synthesis),
    "38": ("nested-38", phase4.nested),
    "39": ("joins-39", phase4.join),
    "40": ("disagreement-40", phase4.disagreement),
    "41": ("exposure-41", phase4.privacy),
    "42": ("lineage-42", phase4.lineage),
    "43": ("playbooks-43", phase4.strategy_comparison),
    "44": ("challenge-44", phase4.transfer_check),
    "45": ("graph-45", phase5.graph),
    "46": ("dependencies-46", phase5.dependency),
    "47": ("departure-47", phase5.departure),
    "48": ("downstream-48", phase5.impact),
    "49": ("late-records-49", phase5.incomplete),
    "50": ("completions-50", phase5.alternatives),
    "51": ("interventions-51", phase5.interventions),
    "52": ("graph-reads-52", phase5.strategy_scale),
    "53": ("ordering-53", phase5.concurrency),
    "54": ("independent-54", phase5.independent),
    "55": ("telemetry-55", phase6.telemetry),
    "56": ("coding-56", phase6.delivery),
    "57": ("receipts-57", phase6.controls),
    "58": ("coverage-58", phase6.coverage),
    "59": ("binding-59", phase6.binding),
    "60": ("revision-60", phase6.revisions),
    "61": ("acquire-61", phase6.workflow),
    "62": ("proposals-62", phase6.ledger),
    "63": ("baseline-63", phase6.comparison),
    "63b": ("conditional-63b", branching.compare_orders),
    "64": ("reviewer-64", pilot.protocol),
    "65": ("actions-65", measure.benchmark),
    "66": ("visibility-66", value_history.run),
    "67": ("reconciliation-67", value_refunds.run),
    "68": ("prices-68", value_cost.run),
    "69": ("packet-69", value_review.run),
    "70": ("attempts-70", value_attempts.run),
    "71": ("split-71", value_split.run),
    "72": ("trust-72", trust.run),
    "83": ("integrity-83", integrity_math.run),
    "84": ("runtime-84", runtime_math.run),
}
