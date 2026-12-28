"""Offline paired shadow review scorecard. See docs/Adoption-89.md for the protocol."""

import argparse
from fractions import Fraction
import json
from math import ceil
from pathlib import Path
from statistics import median, stdev


_ARMS = ("baseline", "assisted")
_LABELS = ("clear", "violation", "unknown")
_FIXED = ("integration_min", "monthly_maintenance_min", "monthly_fee_cents")
_METERS = (
    "review_s",
    "intervention_s",
    "reopen_s",
    "elapsed_s",
    "verification_ms",
    "requests",
    "evidence_usd_micros",
    "intervention_cents",
    "stored_bytes",
)
_PLAN = (
    "assigned",
    "cases_per_month",
    "months",
    "reviewer_cents_per_hour",
    "engineer_cents_per_hour",
    "max_p95_verification_ms",
)


def _fields(record, keys, location):
    if not isinstance(record, dict) or record.keys() != set(keys):
        raise ValueError(f"{location}: expected exactly {', '.join(keys)}")


def _numbers(record, keys, location, minimum=0):
    for key in keys:
        if type(record[key]) is not int or not minimum <= record[key] <= 10**15:
            raise ValueError(f"{location}.{key}: expected integer in [{minimum}, 10^15]")


def _validate(doc):
    _fields(doc, ("evidence", *_PLAN, *_ARMS, "pairs"), "pilot")
    if doc["evidence"] not in ("illustrative", "reported_shadow"):
        raise ValueError("expected illustrative or reported_shadow evidence")
    _numbers(doc, _PLAN, "pilot", 1)
    for arm in _ARMS:
        _fields(doc[arm], _FIXED, arm)
        _numbers(doc[arm], _FIXED, arm)
    if not isinstance(doc["pairs"], list) or len(doc["pairs"]) != doc["assigned"]:
        raise ValueError("include every assigned pair, including abandoned reviews")
    seen = set()
    for i, pair in enumerate(doc["pairs"], 1):
        loc = f"pair {i}"
        _fields(pair, ("slot", "reference", *_ARMS), loc)
        _numbers(pair, ("slot",), loc, 1)
        if pair["slot"] > doc["assigned"] or pair["slot"] in seen:
            raise ValueError(f"{loc}: slots must cover 1 through assigned once")
        seen.add(pair["slot"])
        if pair["reference"] not in _LABELS:
            raise ValueError(f"{loc}: invalid reference")
        for arm in _ARMS:
            row = pair[arm]
            where = f"{loc}.{arm}"
            _fields(row, ("initial", "final", *_METERS), where)
            _numbers(row, _METERS, where)
            for key in ("initial", "final"):
                if row[key] not in (*_LABELS, "abandoned"):
                    raise ValueError(f"{where}: invalid {key}")
            if row["initial"] == "abandoned" and row["final"] != "abandoned":
                raise ValueError(f"{where}: abandonment is terminal")
            if row["initial"] != row["final"] and not row["reopen_s"]:
                raise ValueError(f"{where}: changed disposition requires reopen effort")
            if not row["review_s"] and row["initial"] != "abandoned":
                raise ValueError(f"{where}: missing review time")
            if not row["intervention_s"] and row["intervention_cents"]:
                raise ValueError(f"{where}: intervention charge without intervention")
            if row["elapsed_s"] < _active(row):
                raise ValueError(f"{where}: elapsed time shorter than serial review effort")


def _active(row):
    return row["review_s"] + row["intervention_s"] + row["reopen_s"]


def _usd(cents):
    return float(cents / 100)


def _arm(doc, arm):
    n = doc["assigned"]
    months = doc["months"]
    volume = months * doc["cases_per_month"]
    overhead = doc[arm]
    minutes = overhead["integration_min"] + months * overhead["monthly_maintenance_min"]
    fixed = (
        Fraction(minutes * doc["engineer_cents_per_hour"], 60)
        + months * overhead["monthly_fee_cents"]
    )
    rows = [pair[arm] for pair in doc["pairs"]]
    totals = {key: sum(r[key] for r in rows) for key in _METERS}
    active = sum(map(_active, rows))
    labor = Fraction(active * doc["reviewer_cents_per_hour"], 3600)
    spend = Fraction(totals["evidence_usd_micros"], 10000) + totals["intervention_cents"]
    variable = (labor + spend) / n
    unit = variable + fixed / volume
    effort = Fraction(active, n) + Fraction(minutes * 60, volume)
    # Wrong calls at either review count even if later withdrawn. Credit only final detections.
    wrong_clear = wrong_violation = verified = detected = 0
    false_alarm_cost = 0
    for pair in doc["pairs"]:
        ref, row = pair["reference"], pair[arm]
        calls = (row["initial"], row["final"])
        wrong_clear += "clear" in calls and ref != "clear"
        if "violation" in calls and ref != "violation":
            wrong_violation += 1
            false_alarm_cost += row["intervention_cents"] + Fraction(
                row["intervention_s"] * doc["reviewer_cents_per_hour"], 3600
            )
        verified += row["final"] == ref != "unknown"
        detected += row["final"] == ref == "violation"
    rank = (95 * n - 1) // 100
    result = {
        "totals": totals,
        "active_s": active,
        "mean_active_s": active / n,
        "mean_elapsed_s": totals["elapsed_s"] / n,
        "p95_elapsed_s": sorted(r["elapsed_s"] for r in rows)[rank],
        "p95_verification_ms": sorted(r["verification_ms"] for r in rows)[rank],
        "intervened": sum(r["intervention_s"] > 0 for r in rows),
        "reopened": sum(r["reopen_s"] > 0 for r in rows),
        "wrong_clears": wrong_clear,
        "wrong_violations": wrong_violation,
        "intervention_usd_on_false_alarm_cases": _usd(false_alarm_cost),
        "unknown": sum(r["final"] == "unknown" for r in rows),
        "abandoned": sum(r["final"] == "abandoned" for r in rows),
        "verified": verified,
        "errors_detected": detected,
        "projected_effort_s_per_assigned": float(effort),
        "fixed_horizon_usd": _usd(fixed),
        "variable_usd_per_assigned": _usd(variable),
        "all_in_usd_per_assigned": _usd(unit),
        "usd_per_verified": _usd(unit * n / verified) if verified else None,
        "usd_per_error_detected": _usd(unit * n / detected) if detected else None,
    }
    return result, effort, fixed, variable


def evaluate(doc):
    """Compute aggregates without credentials, case text, loss estimates or adoption claims."""
    _validate(doc)
    n = doc["assigned"]
    volume = doc["months"] * doc["cases_per_month"]
    base, before, base_fixed, base_var = _arm(doc, "baseline")
    assist, after, assist_fixed, assist_var = _arm(doc, "assisted")
    savings = [_active(p["baseline"]) - _active(p["assisted"]) for p in doc["pairs"]]
    mix = {label: sum(p["reference"] == label for p in doc["pairs"]) for label in _LABELS}
    fixed_delta = assist_fixed - base_fixed
    margin = base_var - assist_var
    net = margin * volume - fixed_delta
    wage = Fraction(doc["reviewer_cents_per_hour"], 3600)
    no_labor_gain = net - wage * sum(savings) * volume / n
    extra_detections = assist["errors_detected"] - base["errors_detected"]
    # No lower volume threshold if more cases do not improve the economics.
    break_even = max(0, ceil(fixed_delta / margin)) if margin > 0 else None
    gates = {
        "reported_shadow": doc["evidence"] == "reported_shadow",
        "at_least_20_pairs": n >= 20,
        "both_clear_and_violation_tested": bool(mix["clear"] and mix["violation"]),
        "no_abandonment": base["abandoned"] == assist["abandoned"] == 0,
        "zero_wrong_clears": assist["wrong_clears"] == 0,
        "no_more_false_alarms": assist["wrong_violations"] <= base["wrong_violations"],
        "no_more_unknowns": assist["unknown"] <= base["unknown"],
        "at_least_one_detection": assist["errors_detected"] > 0,
        "no_fewer_detections": assist["errors_detected"] >= base["errors_detected"],
        "no_fewer_verified": assist["verified"] >= base["verified"] > 0,
        "no_more_reopens": assist["reopened"] <= base["reopened"],
        "within_latency_budget": assist["p95_verification_ms"] <= doc["max_p95_verification_ms"],
        "at_least_25_pct_effort_saved": before > 0 and 4 * after <= 3 * before,
        "positive_net": net > 0,
    }
    return {
        "evidence": doc["evidence"],
        "assigned": n,
        "reference_counts": mix,
        "baseline": base,
        "assisted": assist,
        "paired_active_s_saved": {
            "mean": sum(savings) / n,
            "median": median(savings),
            "standard_error": stdev(savings) / n**0.5 if n > 1 else None,
            "faster": sum(s > 0 for s in savings),
            "slower": sum(s < 0 for s in savings),
        },
        "projection": {
            "months": doc["months"],
            "cases": volume,
            "effort_saved_pct": float(100 * (before - after) / before) if before else None,
            "net_capacity_usd": _usd(net),
            "incremental_usd_per_extra_error_detected": (
                _usd(-net * n / (volume * extra_detections)) if extra_detections > 0 else None
            ),
            "additional_monthly_fee_headroom_usd": _usd(net / doc["months"]),
            "break_even_cases_over_horizon": break_even,
            "net_usd_if_no_active_time_saved": _usd(no_labor_gain),
            "break_even_active_s_saved_per_case": float(-no_labor_gain / wage / volume),
        },
        "gates": gates,
        "decision": "consider_larger_shadow" if all(gates.values()) else "hold",
    }


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON key")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonfile", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.jsonfile.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        report = evaluate(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
