"""Score one stage of the pilot. Private rows in, anonymous totals out."""

from __future__ import annotations

from collections import Counter
from math import log
from random import Random
from statistics import fmean
from typing import Any

from lab.pilot import design, engine, rival
from lab.pilot.intake import ARMS, WITHHELD, Export

METHODS = ("vitryc", "sql")


def reference(roles: dict[str, str]) -> str | None:
    """The settled answer, or None. Later checks outrank earlier ones, in both directions."""
    for role in ("final", "recheck", "resolver"):
        if role in roles:
            return roles[role]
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
    """An unsettled case counts against an answer if someone gave the opposite, or nobody looked."""
    opposite = {"clear": "violation", "violation": "clear"}.get(answer)
    given = export.labels.get(case, {}).values()
    return opposite is not None and (not given or opposite in given)


def _rate(errors: int, total: int) -> dict[str, Any]:
    worst = round(design.ceiling(errors, total), 4) if total else None
    return {"errors": errors, "cases": total, "true_rate_could_be": worst}


def _accuracy(
    export: Export, cases: list[str], refs: dict[str, str | None], found: dict[str, str]
) -> dict[str, Any]:
    answer: Counter = Counter((refs[c], found[c]) for c in cases)
    total = lambda label: sum(n for (ref, _), n in answer.items() if ref == label)  # noqa: E731
    unsettled = Counter(
        found[c] for c in cases if refs[c] is None and _maybe_wrong(export, c, found[c])
    )
    open_clear, open_flag = unsettled["clear"], unsettled["violation"]
    labels = {c: export.labels.get(c, {}).values() for c in cases if refs[c] is None}
    open_firm = sum(
        found[c] != "unknown" and (not given or "unknown" in given) for c, given in labels.items()
    )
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
            "answers_without_enough_evidence": _rate(
                missing - answer["unknown", "unknown"] + open_firm, missing + open_firm
            ),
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
    limit, size = design.TIME_LIMIT, export.size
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

    def seconds(case: str, arm: str) -> float:
        return by_case[case][arm]["active_seconds"] if defended(case, arm) else limit

    def cleared(case: str, arm: str) -> bool:
        return refs[case] == "violation" and by_case[case][arm]["label"] == "clear"

    def only_first_may_have_cleared(case: str, ours: str, other: str) -> bool:
        """An unsettled case never excuses a rival; it can only count against the first method."""
        mine, theirs = (by_case[case][arm]["label"] for arm in (ours, other))
        return refs[case] is None and mine == "clear" != theirs and _maybe_wrong(export, case, mine)

    blocks: dict[int, list[str]] = {}
    for case, rows in by_case.items():
        numbers = {r["block"] for r in rows.values()}
        if len(numbers) != 1:
            raise ValueError("reviews.csv: a case belongs to one block")
        blocks.setdefault(numbers.pop(), []).append(case)
    for cases in blocks.values():
        used = {(by_case[c][a]["reviewer"], a) for c in cases for a in ARMS}
        if len(cases) != len(ARMS) or len(used) != len(ARMS) ** 2:
            raise ValueError("reviews.csv: each reviewer uses each method once per block")
        if len({c in hidden for c in cases}) != 1:
            raise ValueError("reviews.csv: a block mixes fresh and withheld-record cases")

    fresh = [cases for _, cases in sorted(blocks.items()) if cases[0] not in hidden]
    masked = [c for cases in blocks.values() for c in cases if c in hidden]
    natural = [c for cases in fresh for c in cases]
    complete = len(natural) >= size.timed and len(masked) >= size.withheld
    result: dict[str, Any] = {
        "fresh_cases_timed": len(natural),
        "withheld_record_cases_timed": len(masked),
        "all_planned_reviews_done": complete,
        "violations_among_fresh_cases": sum(refs[c] == "violation" for c in natural),
        "reviewers": len({r["reviewer"] for r in export.reviews}),
        "methods": {
            arm: {
                "defensible_answers": sum(defended(c, arm) for c in natural),
                "average_minutes": round(fmean(seconds(c, arm) for c in natural) / 60, 1)
                if natural
                else None,
                "violations_cleared": sum(cleared(c, arm) for c in natural),
                "correctly_said_unknown": sum(defended(c, arm) for c in masked),
            }
            for arm in ARMS
        },
        "comparisons": {},
    }
    if not natural:
        return result
    half = size.timed // len(ARMS) // 2
    for ours, other in (("vitryc", "current"), ("vitryc", "sql"), ("sql", "current")):
        gaps = [fmean(log(seconds(c, ours) / seconds(c, other)) for c in cases) for cases in fresh]
        typical = design.saving(gaps)
        total = design.total_saved(
            [seconds(c, ours) for c in natural], [seconds(c, other) for c in natural]
        )
        mine, theirs = result["methods"][ours], result["methods"][other]
        fewer = theirs["defensible_answers"] - mine["defensible_answers"]
        fewer_unknown = theirs["correctly_said_unknown"] - mine["correctly_said_unknown"]
        wins = sum(defended(c, ours) and not defended(c, other) for c in masked)
        losses = sum(defended(c, other) and not defended(c, ours) for c in masked)
        open_clears = sum(only_first_may_have_cleared(c, ours, other) for c in natural)
        kept = (
            fewer <= design.FEWER_ANSWERS * len(natural)
            and fewer_unknown <= 2 * design.FEWER_ANSWERS * len(masked)
            and mine["violations_cleared"] + open_clears <= theirs["violations_cleared"]
        )
        result["comparisons"][f"{ours}_vs_{other}"] = {
            "typical_time_saved": typical and {k: round(v, 3) for k, v in typical.items()},
            "total_time_saved": round(total, 3),
            "answers_as_good": kept,
            "worthwhile_saving_shown": complete
            and kept
            and design.passes(typical)
            and total >= design.TOTAL_HOURS,
            "worthwhile_saving_ruled_out": complete and design.ruled_out(typical),
            "behind_at_halfway": len(gaps) >= half and fmean(gaps[:half]) >= 0,
            "unknown_only_first_right": wins,
            "unknown_only_second_right": losses,
            "better_at_unknown": design.sign_test(wins, losses) <= 0.05,
        }
    return result


Verdict = tuple[str, str]


def _labels_ready(labels: dict[str, Any]) -> Verdict | None:
    """Nothing substantive is decided on labels that may still change."""
    if not labels["blind_recheck_done"]:
        return "not_enough_evidence", "Disputed labels still need the blind recheck."
    if labels["changed_though_undisputed"] and not labels["everything_rechecked"]:
        return "not_enough_evidence", "An undisputed label was wrong, so recheck every label."
    return None


def _past(export: Export, result: dict[str, Any]) -> Verdict:
    size, labels = export.size, result["labels"]
    if waiting := _labels_ready(labels):
        return waiting
    if labels["too_many_unsettled"]:
        return "not_enough_evidence", "Too many cases have no settled answer."

    def errors(method: str, kind: str) -> int:
        return sum(result[g][method][kind]["errors"] for g in ("confirmed", "never_checked"))

    kinds = {
        "missed_violations": "cleared more violations",
        "false_alarms": "raised more false alarms",
        "answers_without_enough_evidence": "answered without enough evidence more often",
    }
    for kind, words in kinds.items():
        if errors("vitryc", kind) > size.allowed:
            return "stop", f"Vitryc {words} than the plan allows."
    if result["paired"]["chance_if_equal"]["sql_better"] <= 0.05 and all(
        errors("sql", kind) <= size.allowed for kind in kinds
    ):
        return "use_sql", "The SQL query was right more often than Vitryc."
    ours = result["confirmed"]["vitryc"]
    violations, clean = ours["missed_violations"]["cases"], ours["false_alarms"]["cases"]
    empty = result["at_normal_volume"]["vitryc"]["groups_with_no_sample"]
    if min(violations, clean) < size.confirmed or labels["never_checked"] < size.unchecked or empty:
        return "not_enough_evidence", "Fewer cases than planned in at least one group."
    worst = [
        sum(
            result[g]["vitryc"]["if_unsettled_cases_go_against_it"][kind]["errors"]
            for g in ("confirmed", "never_checked")
        )
        for kind in kinds
    ]
    if max(worst) > size.allowed:
        return "not_enough_evidence", "It passes only if the unsettled cases go its way."
    held = ours["held_as_unknown"]
    if held["violations"] > 0.1 * violations or held["clean"] > 0.1 * clean:
        return "stop", "Vitryc answered unknown on over 10% of settled cases."
    return "start_timed_stage", "The error limits held. This is not yet a reason to buy."


def _fresh(export: Export, result: dict[str, Any]) -> Verdict:
    timing = result["timing"]
    if not timing or not timing["comparisons"]:
        return "not_enough_evidence", "No timed reviews yet."
    if result["labels"]["too_many_unsettled"]:
        return "not_enough_evidence", "Too many cases have no settled answer."
    today, sql, query = (
        timing["comparisons"][name]
        for name in ("vitryc_vs_current", "vitryc_vs_sql", "sql_vs_current")
    )
    cleared = {arm: row["violations_cleared"] for arm, row in timing["methods"].items()}
    # Rivals can still catch up in the blocks to come, so this waits for the last one.
    if timing["all_planned_reviews_done"] and cleared["vitryc"] > min(
        cleared["sql"], cleared["current"]
    ):
        return "stop", "Reviewers using Vitryc cleared more violations than with another method."
    if today["worthwhile_saving_ruled_out"] or sql["worthwhile_saving_ruled_out"]:
        fallback = "use_sql" if query["worthwhile_saving_shown"] else "keep_current"
        rival_name = "today's process" if today["worthwhile_saving_ruled_out"] else "the SQL query"
        return fallback, f"A worthwhile saving over {rival_name} is ruled out."
    if today["behind_at_halfway"] or sql["behind_at_halfway"]:
        return "stopped_early", "Vitryc was not ahead at halfway. That ends this test, no more."
    if not timing["all_planned_reviews_done"]:
        return "not_enough_evidence", "The planned reviews are not finished."
    if today["worthwhile_saving_shown"] and sql["worthwhile_saving_shown"]:
        return "discuss_paid_use", "Faster than both rivals, with answers as good."
    if not (today["answers_as_good"] and sql["answers_as_good"]):
        return "not_enough_evidence", "Vitryc's answers were not shown to be as good as a rival's."
    return "not_enough_evidence", "The time saving is too uncertain to call either way."


def score(export: Export, found: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    found = found or findings(export)
    refs = {c["case_id"]: reference(export.labels.get(c["case_id"], {})) for c in export.cases}
    before = {
        c: reference({k: v for k, v in roles.items() if k not in ("recheck", "final")})
        for c, roles in ((c, export.labels.get(c, {})) for c in refs)
    }
    disputed = {c for c, r in before.items() if r and any(found[m][c] != r for m in METHODS)}
    checked = {c for c in refs if "recheck" in export.labels.get(c, {})}
    settled = {c for c, r in before.items() if r}
    controls = (checked & settled) - disputed  # An unsettled case had no label to change.
    # A rebuilt case with a hidden record tests "unknown" only; it isn't a sampled refund.
    drawn = [c["case_id"] for c in export.cases if c["stratum"] != WITHHELD]
    confirmed = [c for c in drawn if "verified" in export.labels.get(c, {})]
    unchecked = [c for c in drawn if "verified" not in export.labels.get(c, {})]
    unsettled = sum(refs[c] is None for c in drawn)
    synthetic = export.manifest["evidence"] == "synthetic"
    result: dict[str, Any] = {
        "stage": export.manifest["stage"],
        "counts_as_customer_evidence": not synthetic,
        "warning": "Invented data. It shows that the tools run, nothing about Vitryc's value."
        if synthetic
        else None,
        "input_sha256": export.digest,
        "size": {"name": export.manifest["size"], **export.size._asdict()},
        "labels": {
            "cases": len(drawn),
            "never_checked": len(unchecked),
            "settled": dict(Counter(refs[c] or "unsettled" for c in drawn)),
            "too_many_unsettled": unsettled > design.UNRESOLVED * len(drawn),
            "disputed_before_recheck": len(disputed),
            "changed_by_recheck": sum(refs[c] != before[c] for c in checked & settled),
            "changed_though_undisputed": sum(refs[c] != before[c] for c in controls),
            "everything_rechecked": settled <= checked,
            "blind_recheck_done": disputed <= checked
            and len(controls) >= min(max(10, len(disputed)), len(settled - disputed)),
        },
        # Only confirmed cases support the published error limits. The never-checked group
        # is a different population, so it is counted apart and weighted below.
        "confirmed": {m: _accuracy(export, confirmed, refs, found[m]) for m in METHODS},
        "never_checked": {m: _accuracy(export, unchecked, refs, found[m]) for m in METHODS},
        "paired": _paired(export, refs, found),
        "at_normal_volume": {m: _volume(export, refs, found[m]) for m in METHODS},
        "timing": _timing(export, refs) if export.reviews else None,
    }
    decide = _past if export.manifest["stage"] == "past" else _fresh
    result["decision"], result["because"] = decide(export, result)
    return result
