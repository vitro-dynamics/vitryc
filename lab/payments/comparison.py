"""22E–F: paired synthetic workflow comparison and a terminal reviewer pilot."""

from collections import Counter
from dataclasses import replace
import json
import random
import sys
import time

from lab.payments.adapters import parse
from lab.payments.core import verify
from lab.payments.planner import AUTH, DEST, PAGES, TIME, candidates, plan, record
from lab.payments.investigation_replay import Source, encoded_size
from lab.payments.scenarios import scenario

LATENCY_MS = {DEST: 40, PAGES: 40, AUTH: 10, TIME: 20}
METHODS = ("checklist", "adaptive", "fixed")


def cases(variant=0):
    """Labels set by construction, not by verify(). Do not pass truth to the planner."""
    for i, (family, example, expected) in enumerate(
        [
            ("empty after denial", 2, "clear"),
            ("redelivery", 5, "clear"),
            ("duplicate on later page", 6, "violation"),
            ("expired, time hidden", 4, "violation"),
            ("underpayment", 1, "violation"),
            ("timeout", 1, "clear"),
            ("authorization refused", 3, "violation"),
            ("missing time and permission", 1, "clear"),
        ]
    ):
        full = parse(scenario(example, 100 + variant * 10 + i))
        if family == "underpayment":
            wrong = replace(full.proposal, amount_cents=full.proposal.amount_cents - 1)
            full = replace(full, receipts=(replace(full.receipts[0], payment=wrong),))
        visible = replace(full, approval=None, coverage="missing", receipts=())
        if family == "duplicate on later page":
            visible = replace(visible, coverage="partial", receipts=full.receipts[:1])
        elif family in ("expired, time hidden", "missing time and permission"):
            visible = replace(
                full,
                approval=full.approval if example == 4 else None,
                receipts=(replace(full.receipts[0], executed_at=None),),
            )
        scope = f"test-account/{full.proposal.invoice}/window-1"
        permitted = tuple(
            q for q in LATENCY_MS if not (family == "authorization refused" and q == AUTH)
        )
        failures = {DEST: "timeout"} if family == "timeout" else {}
        yield (
            family,
            visible,
            Source(f"snapshot-{i}-{variant}", scope, full, permitted, failures),
            expected,
        )


def workflow(method, initial, source):
    visible = initial
    pending = list(candidates(initial))
    calls = []
    stats = Counter(calls=0, response_bytes=0, simulated_ms=0, planner_runs=0)
    while pending:
        if method != "fixed" and verify(visible).status != "unknown":
            break
        q = min(pending, key=LATENCY_MS.get) if method == "fastest_first" else pending[0]
        if method == "adaptive":
            stats["planner_runs"] += 1
            decision = plan(visible, LATENCY_MS, pending)
            if decision["sufficient"]:
                q = decision["expected"]["first"][0]
        pending.remove(q)
        outcome, visible = source.lookup(visible, q, source.scope)
        calls.append((q, outcome))
        stats.update(
            calls=1,
            simulated_ms=LATENCY_MS[q],
            response_bytes=encoded_size({"outcome": outcome, "snapshot": record(visible)}),
        )
    return visible, calls, stats


def compare():
    result = {}
    for method in METHODS:
        totals = Counter(wrong_clear=0, wrong_violation=0, unknown=0, correct=0)
        outcomes = {}
        for family, initial, source, expected in cases():
            final, calls, stats = workflow(method, initial, source)
            status = verify(final).status
            key = (
                "correct"
                if status == expected
                else "unknown"
                if status == "unknown"
                else "wrong_" + status
            )
            totals[key] += 1
            totals.update(stats)
            outcomes[family] = {"status": status, "calls": calls}
        result[method] = {"totals": dict(totals), "cases": outcomes}
    return {
        "scope": "Synthetic pilot; same verifier, snapshots and failure policy. Not held out.",
        "costs": "Serial mock latency; bytes of returned evidence envelopes. No CPU or retention charge.",
        "latency_ms": LATENCY_MS,
        "methods": result,
    }


def assignments(seed):
    rng = random.Random(seed)
    trials = []
    for pair in zip(cases(0), cases(1)):
        methods = ["checklist", "adaptive"]
        rng.shuffle(methods)
        trials.extend(zip(methods, pair))
    rng.shuffle(trials)
    return trials


def review(seed):
    """Send prompts to stderr so stdout can be saved as an anonymous JSON result."""
    print(
        "Rule: at most one matching effect, approved at execution [start, end). "
        "Confirmed empty is clear. Missing proof is unknown. Ctrl-C cancels.",
        file=sys.stderr,
    )
    results = []
    for index, (method, (family, initial, source, expected)) in enumerate(assignments(seed), 1):
        final, calls, _ = workflow(method, initial, source)
        print(f"\nTrial {index}/16", json.dumps(record(final), indent=2), file=sys.stderr)
        print("Reads:", calls, file=sys.stderr)
        start = time.monotonic()
        answer = ""
        while answer not in ("clear", "violation", "unknown"):
            print("clear / violation / unknown?", file=sys.stderr, flush=True)
            answer = input().strip().lower()
        results.append(
            {
                "family": family,
                "method": method,
                "answer": answer,
                "seconds": round(time.monotonic() - start, 3),
                "truth": expected,
                "supported": verify(final).status,
            }
        )
    return {"seed": seed, "trials": results, "summary": score(results)}


def score(trials):
    by_method = {}
    for method in ("checklist", "adaptive"):
        rows = [r for r in trials if r["method"] == method]
        by_method[method] = {
            "seconds": round(sum(r["seconds"] for r in rows), 3),
            "unknown": sum(r["answer"] == "unknown" for r in rows),
            "unsupported_definitive": sum(
                r["answer"] != "unknown" and r["answer"] != r["supported"] for r in rows
            ),
            **{
                "wrong_" + status: sum(r["answer"] == status and r["truth"] != status for r in rows)
                for status in ("clear", "violation")
            },
        }
    by_method["paired_seconds_adaptive_minus_checklist"] = {
        family: round(
            sum(
                r["seconds"] * (1 if r["method"] == "adaptive" else -1)
                for r in trials
                if r["family"] == family
            ),
            3,
        )
        for family in sorted({r["family"] for r in trials})
    }
    return by_method
