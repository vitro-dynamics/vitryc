"""Separate reference correctness, evidence support and procedure. No inferred truth labels."""

from collections import Counter, defaultdict
from typing import Iterable
from vitryc.types import Document, Scorecard
from vitryc.adapters import _fields, _id, _int


def _rate(numerator, denominator):
    return dict(
        n=numerator,
        of=denominator,
        percent=round(100 * numerator / denominator, 2) if denominator else None,
    )


def _metrics(rows):
    total = len(rows)
    outcomes = Counter(row["outcome"] for row in rows)
    correct = outcomes["correct"]
    wrong = outcomes["wrong"]
    answered = total - outcomes["no_answer"]
    labeled = correct + wrong
    evidence = Counter(row["verdict"] for row in rows if row["outcome"] != "no_answer")
    decided = evidence["established"] + evidence["refuted"]
    matrix = Counter((r["outcome"], r["verdict"]) for r in rows)
    process = Counter(r["process"] for r in rows)
    return dict(
        attempts=total,
        answered=_rate(answered, total),
        no_answer=outcomes["no_answer"],
        ungraded=outcomes["ungraded"],
        correctness=_rate(correct, labeled),
        reference_coverage=_rate(labeled, answered),
        all_answer_bounds_pct=[
            _rate(n, answered)["percent"] for n in (correct, correct + outcomes["ungraded"])
        ],
        confirmed_correct_per_attempt=_rate(correct, total) if labeled else None,
        evidence=dict(
            coverage=_rate(decided, answered),
            agreement_among_decided=_rate(evidence["established"], decided),
            established=evidence["established"],
            refuted=evidence["refuted"],
            unknown=evidence["unknown"],
        ),
        wrong_answers=dict(
            total=wrong,
            detected=_rate(matrix["wrong", "refuted"], wrong),
            incorrectly_supported=matrix["wrong", "established"],
            deferred=matrix["wrong", "unknown"],
        ),
        correct_answers_refuted=_rate(matrix["correct", "refuted"], correct),
        process_pass=_rate(process[True], total - process[None]),
        correct_but_process_failed=sum(
            r["outcome"] == "correct" and r["process"] is False for r in rows
        ),
        wrong_but_process_passed=sum(
            r["outcome"] == "wrong" and r["process"] is True for r in rows
        ),
        diagnostics=dict(sorted(Counter(r["diagnostic"] for r in rows).items())),
    )


def score_answers(rows: Iterable[Document]) -> Scorecard:
    """Aggregate one audited record per attempt, with explicit missing labels and responses."""
    groups = defaultdict(list)
    seen = set()
    records = []
    for row in rows:
        _fields(row, "id", "model", "outcome", "verdict", "process", "diagnostic")
        if _id(row["id"]) in seen:
            raise ValueError("Duplicate attempt ID")
        seen.add(row["id"])
        if row["outcome"] not in ("correct", "wrong", "ungraded", "no_answer"):
            raise ValueError("Use correct, wrong, ungraded or no_answer")
        if row["verdict"] not in ("established", "refuted", "unknown") or (
            row["outcome"] == "no_answer" and row["verdict"] != "unknown"
        ):
            raise ValueError("Invalid claim verdict")
        if row["process"] is not None and type(row["process"]) is not bool:
            raise ValueError("Use true, false or null for process compliance")
        _id(row["diagnostic"])
        groups[_id(row["model"])].append(row)
        records.append(row)
    return dict(
        format="vitryc-scorecard-v1",
        overall=_metrics(records),
        by_model={k: _metrics(v) for k, v in sorted(groups.items())},
    )


def _grade(view, reference, pin):
    if reference is not None:
        _fields(reference, "version", "pin", "expected")
        if _int(reference["version"]) != view["version"] or reference["pin"] != pin:
            raise ValueError("Adjudication does not match the visible task version")
        if reference["expected"] not in ("clear", "violation", None):
            raise ValueError("Reference must be clear, violation or null")
    if not view["assertion"]:
        return "no_answer"
    if reference is None or reference["expected"] is None:
        return "ungraded"
    return "correct" if view["assertion"] == reference["expected"] else "wrong"


def task_scorecard(scope, known, references, *, template=False):
    """Scan a consistent journal cut. References are supplied separately, never derived from evidence."""
    from vitryc import workspace
    from vitryc.sdk.diagnostics import _diagnose
    from vitryc.journal import archive
    from vitryc.journal.task_events import _exists, _rows, _validate
    from vitryc.sdk.tasks import _view
    from vitryc.rules.gate import _digest

    _int(known)
    if references is not None:
        _fields(references, "known", "tasks")
        if _int(references["known"]) != known or not isinstance(references["tasks"], dict):
            raise ValueError("Use a reference roster for this knowledge cut")
    results = []
    roster = {}
    review = {}
    with workspace.using(scope), archive._connection() as db:
        archive.require_current()
        if db is not None:
            db.execute("BEGIN")
        keys = (
            [r[0] for r in db.execute("SELECT DISTINCT task FROM task_events ORDER BY task")]
            if _exists(db)
            else []
        )
        if references is not None and set(keys) != references["tasks"].keys():
            raise ValueError(
                "Reference roster must cover every task; use null expected for missing labels"
            )
        for key in keys:
            rows = _rows(db, key)
            _validate(key, rows)
            view = _view(rows, known)
            version = view["version"]
            pin = _digest(["vitryc-score-cut-v1", known, rows[:version]])
            if template:
                roster[key] = dict(version=version, pin=pin, expected=None)
                continue
            ref = references["tasks"][key] if references is not None else None
            if references is not None and not isinstance(ref, dict):
                raise ValueError("Supply a versioned task reference")
            diagnostic, _ = _diagnose(
                view, "expiry" if view["expired"] and view["verdict"] == "unknown" else "snapshot"
            )
            outcome = _grade(view, ref, pin)
            if outcome == "wrong" or view["verdict"] != "established":
                review[key] = dict(
                    version=version, outcome=outcome, verdict=view["verdict"], diagnostic=diagnostic
                )
            results.append(
                dict(
                    id=key,
                    model=view["model"],
                    outcome=outcome,
                    verdict=view["verdict"],
                    process=None,
                    diagnostic=diagnostic,
                )
            )
    return (
        dict(known=known, tasks=roster)
        if template
        else dict(known=known, review=review, **score_answers(results))
    )
