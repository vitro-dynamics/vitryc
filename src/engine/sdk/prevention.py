"""Test a proposed fix under a host-defined, paired intervention plan."""

from __future__ import annotations

import json
import re

from vitryc.adapters import _fields, _id
from vitryc.rules.gate import _digest
from vitryc.sdk.claims import FORMAT, review_claim

ARMS = ("baseline", "sham", "change", "revert")


def _pin(value):
    if not re.fullmatch("[0-9a-f]{64}", _id(value)):
        raise ValueError("Expected a SHA-256 pin")
    return value


def _question(case, run):
    question = dict(case["question"])
    question["expected"] = dict(
        source=question.pop("source"), subject=run, revision=case["input_pin"]
    )
    return question


def assess_prevention(plan: dict, trials: list[dict]) -> dict:
    """Recheck local observations against an independently retained plan.

    Require at least two failure reproductions and one unaffected comparison.
    Each case fixes the input revision and proposition. The host must actually
    run the treatments, isolate their state and independently collect outcomes.
    Digests prevent accidental mixing, not forgery by the host.
    """
    _fields(plan, "baseline", "change", "cases")
    old, new = _pin(plan["baseline"]), _pin(plan["change"])
    cases = plan["cases"]
    if old == new or not isinstance(cases, dict) or not 3 <= len(cases) <= 256:
        raise ValueError("Require a distinct treatment and 3–256 cases")
    affected = 0
    revisions = set()
    for name, case in cases.items():
        _id(name)
        _fields(case, "affected", "input_pin", "question")
        if type(case["affected"]) is not bool:
            raise ValueError("Plan the affected and control cases in advance")
        affected += case["affected"]
        revisions.add(_pin(case["input_pin"]))
        q = case["question"]
        _fields(
            q, "source", "at", "known", "field", "op", "claim", "positive", "negative", "proposal"
        )
        if q["proposal"] != q["positive"]:
            raise ValueError("Test a fixed assertion of success")
        # Validate the plan even when this case has no observations yet.
        review_claim(
            _question(case, "planned"),
            dict(format=FORMAT, known=q["known"], record=None, fields={}),
        )
    if not 2 <= affected < len(cases) or len(revisions) != len(cases):
        raise ValueError("Require distinct workloads, two affected cases and a clean control")
    if not isinstance(trials, list) or len(trials) > 4 * len(cases):
        raise ValueError("Unexpected trials")
    seen = set()
    results = {case: {} for case in cases}
    for row in trials:
        _fields(
            row,
            "case",
            "arm",
            "input_pin",
            "change_pin",
            "run_id",
            "request",
            "snapshot",
            "receipt",
        )
        name, arm, run = _id(row["case"]), _id(row["arm"]), _id(row["run_id"])
        if name not in cases or arm not in ARMS or run in seen or arm in results[name]:
            raise ValueError("Unplanned or duplicate observation")
        seen.add(run)
        case = cases[name]
        if row["input_pin"] != case["input_pin"] or row["change_pin"] != (
            new if arm == "change" else old
        ):
            raise ValueError("Workload or treatment changed")
        question = _question(case, run)
        if _digest(question) != _digest(row["request"]):
            raise ValueError("Run or planned question mismatch")
        receipt = review_claim(question, row["snapshot"], check=json.dumps(row["receipt"]).encode())
        results[name][arm] = receipt["reason"]

    incomplete, mismatched = [], []
    for name, observed in results.items():
        for arm in ARMS:
            expected = (
                "contradicted" if cases[name]["affected"] and arm != "change" else "supported"
            )
            if observed.get(arm) not in ("supported", "contradicted"):
                incomplete.append([name, arm])
            elif observed[arm] != expected:
                mismatched.append([name, arm])
    status = (
        "inconclusive" if incomplete else "not_reproduced" if mismatched else "prevented_on_panel"
    )
    return dict(
        format="vitryc-prevention-v1",
        status=status,
        plan_pin=_digest(plan),
        trials_pin=_digest(trials),
        results=results,
        incomplete=incomplete,
        mismatched=mismatched,
    )
