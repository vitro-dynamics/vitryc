"""Score both routes against adjudication. The report holds counts, never IDs or free text."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from statistics import median
from typing import Any, Optional

from engineering.shadow import engines
from engineering.shadow.intake import LABELS, SCHEMA, Adjudication, Export, Label

MIN_TIMED_PAIRS = 5
MIN_CASES = 30
_ROOT = Path(__file__).resolve().parents[2]
_METHOD = (
    "engineering/shadow/engines.py",
    "engineering/shadow/intake.py",
    "engineering/shadow/score.py",
    "vitryc/adapters.py",
    "vitryc/journal/history.py",
    "vitryc/rules/contracts.py",
    "vitryc/rules/policy.py",
)


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    intake: str  # evaluated, refund_not_in_export or contradictory_order
    adjudication: str  # agreed, resolved, unresolved, single or none
    reference: Optional[Label]
    vitryc: Optional[Label]
    sql: Optional[Label]


@dataclass(frozen=True)
class Report:
    aggregate: dict[str, Any]
    cases: tuple[CaseResult, ...]  # Contains case IDs. Keep private.


def _reference(roles: dict[str, Adjudication]) -> tuple[str, Optional[Label]]:
    a, b = roles.get("reviewer_a"), roles.get("reviewer_b")
    if a is None or b is None:
        return ("single" if roles else "none"), None
    if a.label == b.label:
        return "agreed", a.label
    if "resolver" in roles:
        return "resolved", roles["resolver"].label
    return "unresolved", None


def _rate(count: int, of: int) -> dict[str, Any]:
    """Count with a 95% Wilson interval. Zero misses in a small sample is weak evidence."""
    if not of:
        return {"count": count, "of": 0, "low": None, "high": None}
    z, p = 1.959964, count / of
    scale = 1 + z * z / of
    middle = (p + z * z / (2 * of)) / scale
    half = z * ((p * (1 - p) / of + z * z / (4 * of * of)) ** 0.5) / scale
    low, high = max(0.0, middle - half), min(1.0, middle + half)
    return {"count": count, "of": of, "low": round(low, 4), "high": round(high, 4)}


def _arm(pairs: list[tuple[Label, Optional[Label]]], decided: int, total: int) -> dict[str, Any]:
    """`pairs` is (reference, finding). A finding of None was withheld at intake."""

    def count(reference: tuple[str, ...], finding: tuple[Optional[str], ...]) -> int:
        return sum(r in reference and f in finding for r, f in pairs)

    violations = count(("violation",), (*LABELS, None))
    unknowns = count(("unknown",), (*LABELS, None))
    return {
        "decided": _rate(decided, total),
        "correct": _rate(sum(r == f for r, f in pairs), len(pairs)),
        "correct_decisions": sum(r == f != "unknown" for r, f in pairs),
        "missed_violations": _rate(count(("violation",), ("clear",)), violations),
        "violations_held_for_review": _rate(count(("violation",), ("unknown", None)), violations),
        "false_flags": _rate(count(("clear", "unknown"), ("violation",)), len(pairs) - violations),
        "unsupported_clears": _rate(count(("unknown",), ("clear",)), unknowns),
        "confusion": {
            r: {f or "withheld": count((r,), (f,)) for f in (*LABELS, None)} for r in LABELS
        },
    }


def _timing(export: Export, references: dict[str, Optional[Label]]) -> dict[str, Any]:
    if export.reviews is None:
        return {"status": "not_supplied"}
    pairs = [
        (key, arms["baseline"], arms["vitryc"])
        for key, arms in export.reviews.items()
        if len(arms) == 2 and all(r.label is not None for r in arms.values())
    ]
    scored = [(references[key], b.label, v.label) for key, b, v in pairs if references[key]]
    result: dict[str, Any] = {
        "status": "supplied",
        "completed_pairs": len(pairs),
        "cases_without_a_completed_pair": len(export.cases) - len(pairs),
        "abandoned_reviews": sum(
            r.label is None for arms in export.reviews.values() for r in arms.values()
        ),
        "same_reviewer_pairs": sum(b.reviewer == v.reviewer for _, b, v in pairs),
        "baseline_first": sum(b.position == 1 for _, b, _ in pairs),
        "vitryc_first": sum(v.position == 1 for _, _, v in pairs),
        "adjudicated_pairs": len(scored),
        "baseline_correct": sum(r == b for r, b, _ in scored),
        "vitryc_correct": sum(r == v for r, _, v in scored),
    }
    if len(pairs) < MIN_TIMED_PAIRS:
        return {**result, "seconds": None, "withheld": f"fewer than {MIN_TIMED_PAIRS} pairs"}
    return {
        **result,
        "seconds": {
            "baseline_median": median(b.active_seconds for _, b, _ in pairs),
            "vitryc_median": median(v.active_seconds for _, _, v in pairs),
            # Negative means the Vitryc review was faster.
            "median_paired_difference": median(
                v.active_seconds - b.active_seconds for _, b, v in pairs
            ),
        },
    }


def _faster(timing: dict[str, Any]) -> bool:
    seconds = timing.get("seconds")
    return bool(
        seconds
        and timing["cases_without_a_completed_pair"] == 0
        and abs(timing["baseline_first"] - timing["vitryc_first"]) <= 1
        and timing["vitryc_correct"] >= timing["baseline_correct"]
        and 4 * seconds["vitryc_median"] <= 3 * seconds["baseline_median"]
    )


def _method_digest() -> str:
    hashed = hashlib.sha256()
    for name in _METHOD:
        hashed.update(name.encode() + b"\n" + (_ROOT / name).read_bytes())
    return hashed.hexdigest()


def evaluate(export: Export) -> Report:
    exported = {(r.order_id, r.refund_id) for r in export.refunds}
    state = {
        c.case_id: "contradictory_order"
        if c.order_id in export.contradictory_orders
        else "evaluated"
        if (c.order_id, c.refund_id) in exported
        else "refund_not_in_export"
        for c in export.cases
    }
    runnable = [c for c in export.cases if state[c.case_id] == "evaluated"]
    ours, theirs = (
        engines.vitryc_findings(export, runnable),
        engines.sql_findings(export, runnable),
    )
    results = []
    for case in export.cases:
        key = case.case_id
        how, label = _reference(export.adjudications.get(key, {}))
        results.append(CaseResult(key, state[key], how, label, ours.get(key), theirs.get(key)))

    total = len(results)
    scored = [(r.reference, r.vitryc, r.sql) for r in results if r.reference is not None]
    references = {r.case_id: r.reference for r in results}
    votes = [v for roles in export.adjudications.values() for v in roles.values()]
    arms = {
        "vitryc": _arm(
            [(r, v) for r, v, _ in scored],
            sum(r.vitryc in ("clear", "violation") for r in results),
            total,
        ),
        "sql": _arm(
            [(r, s) for r, _, s in scored],
            sum(r.sql in ("clear", "violation") for r in results),
            total,
        ),
    }
    timing = _timing(export, references)
    ran = [(r.vitryc, r.sql) for r in results if r.intake == "evaluated"]
    vitryc_only = sum(v == r != s for r, v, s in scored)
    sql_only = sum(s == r != v for r, v, s in scored)
    present = {r for r, _, _ in scored}
    gates = {
        "authorized_export": export.evidence == "authorized_export",
        "at_least_30_cases": total >= MIN_CASES,
        "consecutive_or_random_sample": export.sampling in ("consecutive", "random"),
        "every_case_adjudicated": len(scored) == total,
        "every_adjudication_blinded": bool(votes) and all(v.blinded for v in votes),
        "clear_and_violation_both_present": {"clear", "violation"} <= present,
        "no_missed_violations": arms["vitryc"]["missed_violations"]["count"] == 0,
        "no_unsupported_clears": arms["vitryc"]["unsupported_clears"]["count"] == 0,
        "no_more_false_flags_than_sql": arms["vitryc"]["false_flags"]["count"]
        <= arms["sql"]["false_flags"]["count"],
        "no_fewer_correct_decisions_than_sql": arms["vitryc"]["correct_decisions"]
        >= arms["sql"]["correct_decisions"],
        "advantage_over_sql_measured": vitryc_only > sql_only or _faster(timing),
    }
    return Report(
        {
            "schema": SCHEMA,
            "evidence": export.evidence,
            "sampling": export.sampling,
            "input_sha256": export.digest,
            "method_sha256": _method_digest(),
            "coverage": {
                "registered_cases": total,
                "distinct_orders": len({c.order_id for c in export.cases}),
                "evaluated": len(runnable),
                "refund_not_in_export": sum(s == "refund_not_in_export" for s in state.values()),
                "contradictory_order": sum(s == "contradictory_order" for s in state.values()),
                "exact_duplicate_rows_ignored": export.exact_duplicates,
            },
            "adjudication": {
                **{
                    name: sum(r.adjudication == name for r in results)
                    for name in ("agreed", "resolved", "unresolved", "single", "none")
                },
                "unblinded_labels": sum(not v.blinded for v in votes),
                "reference": {label: sum(r == label for r, _, _ in scored) for label in LABELS},
            },
            "arms": arms,
            "vitryc_vs_sql": {
                "evaluated": len(ran),
                "same_finding": sum(v == s for v, s in ran),
                "only_vitryc_correct": vitryc_only,
                "only_sql_correct": sql_only,
            },
            "review_timing": timing,
            "gates": gates,
            "decision": "discuss_next_pilot" if all(gates.values()) else "hold",
        },
        tuple(results),
    )
