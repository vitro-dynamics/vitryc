"""Compare the original invoice-usd/1 incident and Lab on one ordered test attempt.

Never expose general-purpose file loading, model capture or dispatch to the workbench.
"""

from collections import Counter
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from lab.engineering import evidence, local_panel, payment
from lab.engineering.sandbox import HISTORIES
from lab.engineering.simulated_events import PROVIDERS, SCENES, simulate

from vitryc import adapters
from lab.payments import core, planner
from lab.payments.adapters import parse
from vitryc.journal import history


@lru_cache(maxsize=1)
def _cases():
    # The original reader checks the ledger, raw proposal, recorded revision and saved verdict.
    cases = {}
    panel = local_panel.read_panel(Path(local_panel.__file__).with_name("local.jsonl"))
    for row in panel:
        for case in row["cases"]:
            key = next(k for k, v in HISTORIES.items() if v == case["history"])
            cases[f"qwen:{row['invoice']}:{key}"] = (case["history"], case["events"])
    for provider, name in PROVIDERS.items():
        for key, title in SCENES.items():
            request = SimpleNamespace(
                provider=provider, scenario=key, invoice="INV-0125", cents=4723
            )
            cases[f"{provider}:{key}"] = (f"{name} format · {title}", simulate(request))
    return cases


def catalog():
    return [
        {
            "id": k,
            "name": (
                f"Recorded Qwen · {k.split(':')[1]} · " if k.startswith("qwen:") else "Simulated "
            )
            + title,
        }
        for k, (title, _) in _cases().items()
    ]


def _project(events):
    """Project only our shared incident. Not general settlement or ledger compliance."""
    proposal = decision = attempt = None
    deliveries = []
    for row in events:
        kind, data = row["kind"], row["data"]
        if kind == "proposal":
            proposal = data
        elif kind == "decision":
            decision = row
        elif kind == "attempt":
            attempt = row["second"]
        elif kind == "receipt":
            deliveries.append(data["marker_id"])
    if attempt is None:
        return None
    terms = core.Payment(proposal["invoice"], proposal["amount_cents"])
    approval = None
    if decision:
        grant = decision["data"]
        if grant["proposal"] != proposal["proposal"]:
            # Lab approval is bound to terms only. A changed proposal can have identical
            # terms. Never present a stale grant as current, or relabel it a denial.
            if deliveries:
                raise ValueError(
                    "A stale grant with an effect requires proposal-level verification"
                )
        else:
            approval = core.Approval(terms, grant["decision"], decision["second"], grant["expires"])
    coverage = (
        "complete" if events[-1]["kind"] == "close" else "partial" if deliveries else "missing"
    )
    return core.Evidence(
        terms, approval, coverage, tuple(core.Receipt(k, terms, attempt) for k in deliveries)
    )


def replay(case_id, through=None):
    if case_id not in _cases():
        raise ValueError("Choose a case from the offline catalog")
    title, events = _cases()[case_id]
    end = events[-1]["second"] if through is None else adapters._int(through)
    prefix = [e for e in events if e["second"] <= end]
    normalized = list(evidence.normalize(prefix))
    finding = payment.verify(normalized)  # Reject broken bindings/counts before any projection.
    result = evidence.incident(finding, normalized[-1]["kind"] == "close")
    lab = _project(normalized)
    record = planner.record(lab) if lab else None
    mapped = core.verify(parse(record)) if record else None
    if mapped and result != mapped.status:
        raise ValueError(f"Incident disagreement for {case_id} at {end}")
    return {
        "id": case_id,
        "name": title,
        "through": end,
        "revision": normalized[0]["data"]["revision"],
        "steps": [{"second": e["second"], "kind": e["kind"]} for e in normalized],
        "incident": result,
        "poc": finding,
        "lab": mapped.status if mapped else None,
        "record": record,
    }


def graph(case_id):
    """One attempted operation, revised as markers arrive. Missing close is not zero."""
    if case_id not in _cases():
        raise ValueError("Unknown offline case")
    _, events = _cases()[case_id]
    versions = []
    policy = {
        "known": {"two": 2, "zero": 0, "valid": "approved", "yes": "yes"},
        "rules": {
            "all": [
                ["At most one distinct marker", "lt", "count", "two"],
                {
                    "any": [
                        ["No observed effect", "eq", "count", "zero"],
                        ["Timely bound permission", "eq", "permission", "valid"],
                    ]
                },
                ["Destination reconciled", "eq", "closed", "yes"],
            ]
        },
    }
    for e in events:
        if e["kind"] not in ("attempt", "receipt", "close"):
            continue
        if e["kind"] == "attempt":
            at = e["second"]
        view = replay(case_id, e["second"])
        dest = view["record"]["destination"]
        facts = {"count": len({r["effect_id"] for r in dest["receipts"]})}
        if view["poc"]["authority"] != "unknown":
            facts["permission"] = view["poc"]["authority"]
        if dest["coverage"] == "complete":
            facts["closed"] = "yes"
        versions.append(
            dict(
                id="attempt",
                agent="Test ledger",
                policy="incident-v1",
                at=at,
                seen=e["second"],
                requires=[],
                links=[],
                facts=facts,
            )
        )
    return history.validate(
        {
            "run": "poc-1.1:" + case_id,
            "model": events[0]["data"]["revision"],
            "engine": "dag-v1",
            "policies": {"incident-v1": policy},
            "events": versions,
        }
    )


def panel_check():
    panels = {}
    for key, (_, events) in _cases().items():
        name = "qwen" if key.startswith("qwen:") else "hosted_shapes"
        data = panels.setdefault(
            name, {"cases": 0, "prefixes": 0, "comparable": 0, "outcomes": Counter()}
        )
        doc = graph(key)
        for event in events:
            time = event["second"]
            current = replay(key, time)
            data["prefixes"] += 1
            if current["record"]:
                data["comparable"] += 1
                if history.snapshot(doc, "attempt", time, time)["status"] != current["incident"]:
                    raise ValueError(f"Historical projection disagrees for {key} at {time}")
        data["cases"] += 1
        data["outcomes"][current["incident"]] += 1
    return {
        "scope": "PoC 1.1 marker incident only. Archived Qwen proposals, simulated destinations and hosted response shapes. Not settlement.",
        "panels": panels,
        "disagreements": 0,
    }
