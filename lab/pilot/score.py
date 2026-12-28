"""Score one stage of the pilot. Private rows in, anonymous totals out."""

from __future__ import annotations

from collections import Counter
from math import log
from random import Random
from statistics import fmean, median
from typing import Any

from lab.pilot import design, engine, rival
from lab.pilot.intake import ARMS, WITHHELD, Export

METHODS = ("vitryc", "sql")
MIN_BLOCKS = 10  # Half of the smallest useful timed stage; below this no timing claim.


def reference(roles: dict[str, str]) -> str | None:
    """The settled answer, or None. A blind recheck outranks everything, in both directions."""
    if "recheck" in roles:
        return roles["recheck"]
    if "resolver" in roles:
        return roles["resolver"]
    first, second = roles.get("reviewer_a"), roles.get("reviewer_b")
    if "verified" in roles:
        return roles["verified"] if {first, second} <= {None, roles["verified"]} else None
    return first if first == second else None


def findings(export: Export) -> dict[str, dict[str, str]]:
    ours = {k: p.finding for k, p in engine.packets(export).items()}
    db = rival.open_export(export.folder)
    answers = rival.findings(db, **export.manifest["policy"])
    theirs = {case: finding for case, (finding, _) in answers.items()}
    if ours.keys() != theirs.keys():
        raise ValueError("The two methods must answer the same cases")
    return {"vitryc": ours, "sql": theirs}


def recheck(export: Export, seed: int) -> list[str]:
    """Cases for a blind second look: every disputed one, hidden among as many undisputed.

    Rechecking only the disputes would let label changes help the tools and never hurt them.
    """
    found = findings(export)
    settled = {c: ref for c in found["sql"] if (ref := reference(export.labels.get(c, {})))}
    disputed = [c for c, ref in settled.items() if any(found[m][c] != ref for m in METHODS)]
    rest = sorted(settled.keys() - set(disputed))
    rng = Random(seed)
    chosen = disputed + rng.sample(rest, min(len(rest), max(10, len(disputed))))
    return rng.sample(sorted(chosen), len(chosen))


def _maybe_wrong(export: Export, case: str, answer: str) -> bool:
    """An unsettled case counts against an answer only if someone gave the opposite one."""
    opposite = {"clear": "violation", "violation": "clear"}.get(answer)
    return opposite in export.labels.get(case, {}).values()


def _rate(errors: int, total: int) -> dict[str, Any]:
    worst = round(design.ceiling(errors, total), 4) if total else None
    return {"errors": errors, "cases": total, "true_rate_could_be": worst}


def _accuracy(export: Export, refs: dict[str, str | None], found: dict[str, str]) -> dict[str, Any]:
    # A rebuilt case with a hidden record tests "unknown" only; it isn't a sampled refund.
    cases = [c["case_id"] for c in export.cases if c["stratum"] != WITHHELD]
    answer: Counter = Counter((refs[c], found[c]) for c in cases)
    total = lambda label: sum(n for (ref, _), n in answer.items() if ref == label)  # noqa: E731
    unsettled = Counter(
        found[c] for c in cases if refs[c] is None and _maybe_wrong(export, c, found[c])
    )
    open_clear, open_flag = unsettled["clear"], unsettled["violation"]
    violations, clean, missing = (total(label) for label in ("violation", "clear", "unknown"))
    return {
        "missed_violations": _rate(answer["violation", "clear"], violations),
        "false_alarms": _rate(answer["clear", "violation"], clean),
        "answers_without_enough_evidence": _rate(missing - answer["unknown", "unknown"], missing),
        "held_as_unknown": {
            "violations": answer["violation", "unknown"],
            "clean": answer["clear", "unknown"],
        },
        # The harshest reading: every case left open turns out to be this method's error.
        "if_unsettled_cases_go_against_it": {
            "missed_violations": _rate(answer["violation", "clear"] + open_clear, violations + open_clear),
            "false_alarms": _rate(answer["clear", "violation"] + open_flag, clean + open_flag),
        },
    }  # fmt: skip


def _volume(export: Export, refs: dict[str, str | None], found: dict[str, str]) -> dict[str, Any]:
    """Undo the enrichment: weight each group by its real share of the merchant's refunds."""
    strata = export.manifest["strata"]
    everything = sum(strata.values())
    result: dict[str, Any] = {}
    kinds = {"missed_violations": ("violation", "clear"), "false_alarms": ("clear", "violation")}
    sampled = {s: [c for c in export.cases if c["stratum"] == s] for s in strata}
    empty = sorted(s for s, cases in sampled.items() if not cases)
    for name, (truth, answer) in kinds.items():
        groups = []
        for stratum, cases in sampled.items():
            wrong = sum(
                found[case] == answer
                and (refs[case] == truth or (not refs[case] and _maybe_wrong(export, case, answer)))
                for case in (c["case_id"] for c in cases)
            )
            groups.append((strata[stratum] / everything, wrong, len(cases)))
        seen = [(share, k, n) for share, k, n in groups if n]
        result[f"{name}_per_1000"] = None if empty else {
            "estimate": round(1000 * sum(share * k / n for share, k, n in seen), 1),
            "could_be_up_to": round(1000 * design.volume_ceiling(groups), 1),
        }  # fmt: skip
    return {**result, "groups_with_no_sample": empty}


def _paired(export: Export, refs: dict[str, str | None], found: dict[str, dict[str, str]]) -> dict[str, Any]:  # fmt: skip
    settled = {c: ref for c, ref in refs.items() if ref}
    right = {m: {c for c, ref in settled.items() if found[m][c] == ref} for m in METHODS}
    ours, theirs = right["vitryc"] - right["sql"], right["sql"] - right["vitryc"]
    return {
        "cases": len(settled),
        "only_vitryc_right": len(ours),
        "only_sql_right": len(theirs),
        "chance_if_equal": {
            "vitryc_better": round(design.sign_test(len(ours), len(theirs)), 4),
            "sql_better": round(design.sign_test(len(theirs), len(ours)), 4),
        },
    }


def _timing(export: Export, refs: dict[str, str | None]) -> dict[str, Any]:
    limit = export.plan["time_limit_seconds"]
    hidden = {c["case_id"] for c in export.cases if c["stratum"] == WITHHELD}
    by_case: dict[str, dict[str, dict[str, Any]]] = {}
    for row in export.reviews:
        by_case.setdefault(row["case_id"], {})[row["arm"]] = row
    if any(set(rows) != set(ARMS) for rows in by_case.values()):
        raise ValueError("reviews.csv: every reviewed case needs all three methods")

    def defended(case: str, arm: str) -> bool:
        row = by_case[case][arm]
        return (
            refs[case] is not None
            and row["label"] == refs[case]
            and row["supported"] == "yes"
            and row["active_seconds"] <= limit
        )

    def seconds(case: str, arm: str) -> int:
        return by_case[case][arm]["active_seconds"] if defended(case, arm) else limit

    # Rebuild blocks from the assignment itself: consecutive triples in each reviewer's order.
    blocks: dict[tuple[Any, ...], list[str]] = {}
    for case, rows in by_case.items():
        block = {(r["sequence"] - 1) // len(ARMS) for r in rows.values()}
        if len(block) != 1:
            raise ValueError("reviews.csv: sequence does not match the registered blocks")
        people = tuple(sorted(r["reviewer"] for r in rows.values()))
        blocks.setdefault((block.pop(), people), []).append(case)
    for cases in blocks.values():
        used = {(by_case[c][a]["reviewer"], a) for c in cases for a in ARMS}
        if len(cases) != len(ARMS) or len(used) != len(ARMS) ** 2:
            raise ValueError("reviews.csv: each reviewer uses each method once per block")
        if len({c in hidden for c in cases}) != 1:
            raise ValueError("reviews.csv: a block mixes fresh and withheld-record cases")

    fresh = [cases for _, cases in sorted(blocks.items()) if cases[0] not in hidden]
    masked = [c for cases in blocks.values() for c in cases if c in hidden]
    natural = [c for cases in fresh for c in cases]
    result: dict[str, Any] = {
        "fresh_cases_timed": len(natural),
        "withheld_record_cases_timed": len(masked),
        "reviewers": len({r["reviewer"] for r in export.reviews}),
        "methods": {
            arm: {
                "defensible_answers": sum(defended(c, arm) for c in natural),
                "median_minutes_counting_failures_as_the_limit": round(
                    median(seconds(c, arm) for c in natural) / 60, 1
                )
                if natural
                else None,
                "violations_cleared": sum(
                    refs[c] == "violation" and by_case[c][arm]["label"] == "clear" for c in natural
                ),
                "correctly_said_unknown": sum(defended(c, arm) for c in masked),
            }
            for arm in ARMS
        },
        "comparisons": {},
    }
    for ours, other in (("vitryc", "current"), ("vitryc", "sql"), ("sql", "current")):
        gaps = [fmean(log(seconds(c, ours) / seconds(c, other)) for c in cases) for cases in fresh]
        saved = design.saving(gaps)
        wins = sum(defended(c, ours) and not defended(c, other) for c in masked)
        losses = sum(defended(c, other) and not defended(c, ours) for c in masked)
        half = export.plan["timed_cases"] // len(ARMS) // 2
        result["comparisons"][f"{ours}_vs_{other}"] = {
            "time_saved": saved and {k: round(v, 3) for k, v in saved.items()},
            "worthwhile_saving_shown": len(gaps) >= MIN_BLOCKS and design.passes(saved),
            "worthwhile_saving_ruled_out": len(gaps) >= MIN_BLOCKS and design.ruled_out(saved),
            "halfway_stop": bool(half >= 5 and len(gaps) >= half and fmean(gaps[:half]) >= 0),
            "unknown_only_first_right": wins,
            "unknown_only_second_right": losses,
            "better_at_unknown": design.sign_test(wins, losses) <= 0.05,
        }
    return result


def _past(export: Export, result: dict[str, Any]) -> tuple[str, str]:
    plan, ours = export.plan, result["methods"]["vitryc"]
    worst = ours["if_unsettled_cases_go_against_it"]
    misses, alarms = worst["missed_violations"], worst["false_alarms"]
    if ours["missed_violations"]["errors"] > plan["allowed_misses"]:
        return "stop", "Vitryc cleared more violations than the plan allows."
    if ours["false_alarms"]["errors"] > plan["allowed_false_alarms"]:
        return "stop", "Vitryc raised more false alarms than the plan allows."
    if result["paired"]["chance_if_equal"]["sql_better"] <= 0.05:
        return "use_sql", "The SQL query was right more often than Vitryc."
    if result["labels"]["unsettled_percent"] > plan["unresolved_percent"]:
        return "not_enough_evidence", "Too many cases have no settled answer."
    if not result["labels"]["blind_recheck_done"]:
        return "not_enough_evidence", "Disputed labels still need the blind recheck."
    if result["labels"]["changed_though_undisputed"]:
        return "not_enough_evidence", "The recheck changed a label nobody disputed. Recheck all."
    known = ours["missed_violations"]["cases"], ours["false_alarms"]["cases"]
    if known[0] < plan["violations"] or known[1] < plan["clean"]:
        return "not_enough_evidence", "Fewer violations or clean cases than planned."
    if misses["errors"] > plan["allowed_misses"] or alarms["errors"] > plan["allowed_false_alarms"]:
        return "not_enough_evidence", "It passes only if the unsettled cases go its way."
    held = ours["held_as_unknown"]
    if 10 * held["violations"] > known[0] or 10 * held["clean"] > known[1]:
        return "stop", "Vitryc answered unknown on over 10% of settled cases."
    return "start_timed_stage", "The error limits held. This is not yet a reason to buy."


def _fresh(export: Export, result: dict[str, Any]) -> tuple[str, str]:
    timing, plan = result["timing"], export.plan
    if not timing:
        return "not_enough_evidence", "No timed reviews yet."
    compared = timing["comparisons"]
    today, sql = compared["vitryc_vs_current"], compared["vitryc_vs_sql"]
    fallback = (
        "use_sql" if compared["sql_vs_current"]["worthwhile_saving_shown"] else "keep_current"
    )
    cleared = {arm: row["violations_cleared"] for arm, row in timing["methods"].items()}
    if cleared["vitryc"] > min(cleared["sql"], cleared["current"]):
        return "stop", "Reviewers using Vitryc cleared more violations than with another method."
    if result["labels"]["unsettled_percent"] > plan["unresolved_percent"]:
        return "not_enough_evidence", "Too many cases have no settled answer."
    if today["halfway_stop"] or today["worthwhile_saving_ruled_out"]:
        return fallback, "Vitryc saved no worthwhile time over today's process."
    if sql["halfway_stop"] or sql["worthwhile_saving_ruled_out"]:
        return fallback, "Vitryc saved no worthwhile time over the SQL query and checklist."
    if timing["fresh_cases_timed"] < plan["timed_cases"]:
        return "not_enough_evidence", "Fewer timed cases than planned."
    if today["worthwhile_saving_shown"] and sql["worthwhile_saving_shown"]:
        return "discuss_paid_use", "Vitryc was faster to a defensible answer than both rivals."
    return "not_enough_evidence", "The time saving is too uncertain to call either way."


def score(export: Export, found: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    found = found or findings(export)
    refs = {c["case_id"]: reference(export.labels.get(c["case_id"], {})) for c in export.cases}
    first = {
        c: reference({k: v for k, v in export.labels.get(c, {}).items() if k != "recheck"})
        for c in refs
    }
    disputed = {c for c, r in first.items() if r and any(found[m][c] != r for m in METHODS)}
    checked = {c for c, roles in export.labels.items() if "recheck" in roles}
    unsettled = sum(ref is None for ref in refs.values())
    synthetic = export.manifest["evidence"] == "synthetic"
    undisputed = checked - disputed
    result: dict[str, Any] = {
        "stage": export.manifest["stage"],
        "counts_as_customer_evidence": not synthetic,
        "warning": "Invented data. It shows that the tools run, nothing about Vitryc's value."
        if synthetic
        else None,
        "input_sha256": export.digest,
        "plan": export.plan,
        "labels": {
            "cases": len(refs),
            "settled": dict(Counter(ref or "unsettled" for ref in refs.values())),
            "unsettled_percent": round(100 * unsettled / len(refs), 1),
            "disputed_before_recheck": len(disputed),
            "changed_by_recheck": sum(refs[c] != first[c] for c in checked),
            "changed_though_undisputed": sum(refs[c] != first[c] for c in undisputed),
            "blind_recheck_done": disputed <= checked
            and len(undisputed) >= min(max(10, len(disputed)), len(first) - len(disputed)),
        },
        "methods": {m: _accuracy(export, refs, found[m]) for m in METHODS},
        "paired": _paired(export, refs, found),
        "at_normal_volume": {m: _volume(export, refs, found[m]) for m in METHODS},
        "timing": _timing(export, refs) if export.reviews else None,
    }
    decide = _past if export.manifest["stage"] == "past" else _fresh
    result["decision"], result["because"] = decide(export, result)
    return result
