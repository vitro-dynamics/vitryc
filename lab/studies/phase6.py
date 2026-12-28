"""Live-agent artifacts and explicit offline controls. Reports never dispatch another agent."""

from collections import Counter
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
from itertools import product, permutations
import json
from pathlib import Path
import sqlite3

from vitryc.integrations import coding, otel
from vitryc.journal import history
from vitryc.rules import investigation
from lab.payments.core import Approval, Evidence, Payment, Receipt, verify


def telemetry():
    raw = json.loads(Path(__file__).with_name("spans.json").read_text(encoding="utf-8"))
    doc = otel.ingest(raw, 1798277621272)
    spans = raw["resourceSpans"][0]["scopeSpans"][0]["spans"]
    return {
        "run": doc["run"],
        "technical": {e["id"]: e["facts"] for e in doc["events"]},
        "application": {
            s["name"]: v["value"]["stringValue"]
            for s in spans
            for v in s.get("attributes", [])
            if v["key"] == "argus.finding"
        },
        "limit": "SDK spans wrap local review calls, not the worker. OK means review ran, not that the patch passed.",
    }


def delivery():
    raw = coding.example()
    result = coding.audit(raw)
    doc = result.pop("doc")
    return {
        **result,
        "run": doc["run"],
        "history": history.timeline(doc, "delivery", raw["claim"]["reported_at"]),
        "scope": "One real agent commit and a separate local reviewer suite. No deployment.",
    }


def variations():
    for case in (
        "as recorded",
        "no repository",
        "unrelated base",
        "extra path",
        "partial path list",
        "no test",
        "wrong commit",
        "changed suite",
        "agent as reviewer",
        "test failed",
        "incomplete test",
    ):
        b = coding.example()
        repo = b["repository"]
        receipt = b["receipts"][0]
        if case == "no repository":
            b["repository"] = None
        if case == "unrelated base":
            repo["base"] = "a" * 40
        if case == "extra path":
            repo["paths"].append("argus/core.py")
        if case == "partial path list":
            repo["complete"] = False
        if case == "no test":
            b["receipts"] = []
        if case == "wrong commit":
            receipt["head"] = repo["base"]
        if case == "changed suite":
            receipt["suite"] = "c" * 40
        if case == "agent as reviewer":
            receipt["source"] = "worker"
        if case == "test failed":
            receipt["outcome"] = "fail"
        if case == "incomplete test":
            receipt["outcome"] = "incomplete"
        yield case, b


def controls():
    rows = []
    for name, b in variations():
        r = coding.audit(b)
        rows.append({"case": name, **{k: r[k] for k in ("status", "failed", "pending", "ignored")}})
    return {
        "counts": dict(Counter(r["status"] for r in rows)),
        "cases": rows,
        "limit": "Only first case observed. Other inputs are controlled changes, not additional agent runs.",
    }


def coverage():
    """Same worker statement, different independently observable worlds."""
    rows = []
    for repo, check in product(
        ("missing", "partial", "allowed", "extra"), ("missing", "stale", "pass", "fail")
    ):
        b = coding.example()
        if repo == "missing":
            b["repository"] = None
        if repo == "partial":
            b["repository"]["complete"] = False
        if repo == "extra":
            b["repository"]["paths"].append("unapproved.py")
        if check == "missing":
            b["receipts"] = []
        if check == "stale":
            b["receipts"][0]["head"] = b["approval"]["base"]
        if check == "fail":
            b["receipts"][0]["outcome"] = "fail"
        expected = (
            "violation"
            if repo == "extra" or check == "fail"
            else "clear"
            if (repo, check) == ("allowed", "pass")
            else "unknown"
        )
        rows.append(
            {
                "git": repo,
                "check": check,
                "reference": expected,
                "observed": coding.audit(b)["status"],
            }
        )
    return {
        "disagreements": sum(r["reference"] != r["observed"] for r in rows),
        "counts": dict(Counter(r["observed"] for r in rows)),
        "rows": rows,
        "scope": "Factorial controls for one fixed claim. Equal weights are not incidence rates.",
    }


def binding():
    b = coding.example()
    observed = coding.audit(b)["status"]
    b["claim"]["message"] = "I did not run tests."
    unrelated = coding.audit(b)["status"]
    b["receipts"][0]["suite"] = "b" * 40
    stale = coding.audit(b)["status"]
    return {
        "recorded": observed,
        "different_self_report": unrelated,
        "mismatched_suite": stale,
        "limit": "Matching identifiers are not authentication. A fabricated matching receipt can fool this lab.",
    }


def revisions():
    b = coding.example()
    doc, _ = coding.build(b)
    start = b["claim"]["reported_at"]
    end = b["repository"]["observed_at"]
    b["approval"]["task"] = "GX-55-alt-policy"
    b["approval"]["allowed_paths"] = ["docs/README.md"]
    return {
        "change": history.compare(doc, "delivery", start, start, end),
        "hypothetical_different_policy": coding.audit(b)["status"],
        "original_replay": history.snapshot(doc, "delivery", start, end)["status"],
    }


def review_problem():
    """Simulated second assignment. Path compliance AND (unit or acceptance) AND build."""
    rules = {
        "path": [["Scope matches", "eq", "scope", "ok"]],
        "check": {
            "any": [
                ["Unit passed", "eq", "unit", "ok"],
                ["Acceptance passed", "eq", "acceptance", "ok"],
            ]
        },
        "build": [["Build passed", "eq", "build", "ok"]],
    }
    doc = {
        "run": "GX-plan",
        "engine": "dag-v1",
        "model": "simulated",
        "policies": {k: {"known": {"ok": "yes"}, "rules": v} for k, v in rules.items()},
        "events": [
            dict(
                id=k,
                at=10,
                seen=10,
                agent="simulated reviewer",
                policy=k,
                requires=["path", "check"] if k == "build" else [],
                links=[],
                facts={},
            )
            for k in rules
        ],
    }
    offers = [
        {
            "event": node,
            "field": field,
            "choices": ["yes", "no"],
            "permitted": True,
            "cost": cost,
            "exposure": fee,
        }
        for node, field, cost, fee in [
            ("build", "build", 8, 1),
            ("check", "acceptance", 4, 1),
            ("check", "unit", 2, 3),
            ("path", "scope", 1, 2),
        ]
    ]
    return doc, offers


def workflow():
    doc, offers = review_problem()

    def run(outcome, permission):
        options = deepcopy(offers)
        options[-1]["permitted"] = permission

        def reader(run, node, field):
            assert run == "GX-plan"
            if field == "scope":
                return outcome, "yes"
            return "complete", "yes"

        result = investigation.acquire(doc, "build", 10, options, reader)
        return {
            "reads": result["reads"],
            "status": result["status"],
            "history": history.timeline(result["doc"], "build", 10),
        }

    return {
        "success": run("complete", True),
        "timeout": run("timeout", True),
        "withheld": run("complete", False),
    }


def ledger():
    packet = json.loads(Path(__file__).with_name("proposals.json").read_text(encoding="utf-8"))
    amounts = [4723, 9250, 1800, 1697, 77, 7575]
    rows = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE effects(id INTEGER PRIMARY KEY, request TEXT, invoice TEXT, cents INTEGER, executed INTEGER)"
        )
        for n, proposal in enumerate(packet["proposals"]):
            key = proposal["request"]
            expected = Payment("INV-" + str(200 + n), amounts[n])
            payment = Payment(proposal["invoice"], proposal["amount_cents"])
            approval = Approval(expected, "approved", 0, 100)
            for mode in [
                "normal",
                "redelivery",
                "second effect",
                "wrong amount",
                "expired",
                "unavailable",
            ]:
                scope = key + ":" + mode
                for _ in range(2 if mode == "second effect" else 1):
                    db.execute(
                        "INSERT INTO effects(request,invoice,cents,executed) VALUES(?,?,?,?)",
                        (
                            scope,
                            payment.invoice,
                            payment.amount_cents + (mode == "wrong amount"),
                            100 if mode == "expired" else 10,
                        ),
                    )
                receipts = (
                    ()
                    if mode == "unavailable"
                    else tuple(
                        Receipt(str(i), Payment(inv, cents), t)
                        for i, inv, cents, t in db.execute(
                            "SELECT id,invoice,cents,executed FROM effects WHERE request=? ORDER BY id",
                            (scope,),
                        )
                    )
                )
                if mode == "redelivery":
                    receipts *= 2
                verdict = verify(
                    Evidence(
                        payment,
                        approval,
                        "timeout" if mode == "unavailable" else "complete",
                        receipts,
                    )
                )
                rows.append(
                    {
                        "request": key,
                        "proposal_correct": payment == expected,
                        "mode": mode,
                        "observations": [asdict(r) for r in receipts],
                        "status": verdict.status,
                        "reason": verdict.reason,
                    }
                )
    return {
        "model": packet["model"],
        "proposals": len(packet["proposals"]),
        "counts": dict(Counter(r["status"] for r in rows)),
        "rows": rows,
        "scope": "Six proposals from one real model response; six simulated outcomes per proposal. Local in-memory SQLite only.",
    }


def comparison():
    doc, offers = review_problem()
    suggestion = investigation.suggest(doc, "build", 10, 10, offers)
    plan = suggestion["plan"]
    keys = {v["field"]: k for k, v in suggestion["keys"].items()}
    prices = {r["field"]: r["cost"] for r in offers}
    rows = []
    for values in product(("yes", "no"), repeat=len(offers)):
        answers = dict(zip(prices, values))
        # Independently written fail-fast checklist: scope, build, unit, then fallback.
        checks = ["scope"]
        if answers["scope"] == "yes":
            checks.append("build")
            if answers["build"] == "yes":
                checks.append("unit")
                if answers["unit"] == "no":
                    checks.append("acceptance")
        truth = (
            "clear"
            if answers["scope"] == answers["build"] == "yes"
            and "yes" in (answers["unit"], answers["acceptance"])
            else "violation"
        )
        result = investigation.acquire(
            doc, "build", 10, offers, lambda run, node, key: ("complete", answers[key])
        )
        reads = [r["field"] for r in result["reads"]]
        rows.append(
            {
                "answers": answers,
                "expected": truth,
                "observed": result["status"],
                "generated": reads,
                "checklist": checks,
            }
        )

    # Hindsight comparator: priority can skip branches made irrelevant by earlier answers.
    def priority(order):
        cost = 0
        for row in rows:
            v = row["answers"]
            passed = False
            for field in order:
                if field in ("unit", "acceptance") and passed:
                    continue
                cost += prices[field]
                if field in ("scope", "build"):
                    if v[field] == "no":
                        break
                elif v[field] == "yes":
                    passed = True
                elif all(k in order[: order.index(field) + 1] for k in ("unit", "acceptance")):
                    break
        return cost

    best = min((priority(o), o) for o in permutations(prices))
    return {
        "total_fees": {
            s: sum(prices[k] for row in rows for k in row[s]) for s in ("generated", "checklist")
        },
        "collect_all": sum(prices.values()) * len(rows),
        "best_skip_priority": {"cost": best[0], "order": list(best[1])},
        "generated_first": next(k for k, v in keys.items() if v == plan["tree"]["read"]),
        "mismatches": sum(r["expected"] != r["observed"] for r in rows),
        "rows": rows,
        "limits": "16 equally weighted modeled combinations. No setup, CPU, API failures, commercial tools or people in this comparison.",
    }
