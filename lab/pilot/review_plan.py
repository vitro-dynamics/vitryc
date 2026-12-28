"""Assign and collect the timed reviews: every case, by every method, from different people.

Three reviewers and three methods make a block of three cases. Within a block each reviewer
uses each method once, so a slow reviewer cannot favor a method. Everyone works through the
blocks in the same order, which is what makes the halfway look possible.
"""

from __future__ import annotations

import csv
import io
from random import Random
import re
from typing import Any

from lab.pilot.intake import ARMS, LABELS, WITHHELD

SHEET = "reviewer block sequence case_id arm active_seconds label supported".split()
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def blocks(cases: list[dict[str, Any]], seed: int) -> list[list[str]]:
    """Blocks never mix fresh cases with withheld-record cases; those are analyzed apart."""
    rng, grouped = Random(seed), []
    for hidden in (False, True):
        ids = sorted(c["case_id"] for c in cases if (c["stratum"] == WITHHELD) == hidden)
        if len(ids) % len(ARMS):
            raise ValueError(f"Use a multiple of {len(ARMS)} fresh and withheld-record cases")
        rng.shuffle(ids)
        grouped.append([ids[i : i + len(ARMS)] for i in range(0, len(ids), len(ARMS))])
    # Spread both kinds evenly, so each half of the test has its share of both.
    spread = [((i + rng.random()) / len(g), b) for g in grouped for i, b in enumerate(g)]
    return [block for _, block in sorted(spread)]


def plan(cases: list[dict[str, Any]], reviewers: list[str], seed: int) -> list[dict[str, Any]]:
    size = len(ARMS)
    if len(set(reviewers)) != len(reviewers) or len(reviewers) % size or not reviewers:
        raise ValueError(f"Name {size} different reviewers, or a multiple of {size}")
    if not all(_ID.fullmatch(name) for name in reviewers + [c["case_id"] for c in cases]):
        raise ValueError("Use pseudonyms made of letters, digits, - and _")
    groups = [reviewers[i : i + size] for i in range(0, len(reviewers), size)]
    rng = Random(f"assign-{seed}")
    count: dict[str, int] = dict.fromkeys(reviewers, 0)
    tasks = []
    for number, block in enumerate(blocks(cases, seed), 1):
        people = rng.sample(groups[(number - 1) % len(groups)], size)
        arms = rng.sample(ARMS, size)
        for row, reviewer in enumerate(people):
            work = [(case, arms[(row + column) % size]) for column, case in enumerate(block)]
            rng.shuffle(work)
            for case, arm in work:
                count[reviewer] += 1
                tasks.append(
                    dict(
                        reviewer=reviewer,
                        block=number,
                        sequence=count[reviewer],
                        case_id=case,
                        arm=arm,
                    )
                )
    return sorted(tasks, key=lambda t: (t["reviewer"], t["sequence"]))


def sheet(tasks: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, SHEET, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(tasks)
    return out.getvalue()


def collect(text: str, tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Accept only the registered assignment. Abandoned reviews stay in; blanks are refused.

    Whole blocks may be missing from the end, because the halfway rule can stop the test.
    """
    reader = csv.DictReader(io.StringIO(text), strict=True)
    if reader.fieldnames != SHEET:
        raise ValueError(f"Review sheet columns must be exactly {','.join(SHEET)}")
    planned = {(t["reviewer"], str(t["sequence"]), t["case_id"], t["arm"]): t for t in tasks}
    done, skipped = [], set()
    for line, row in enumerate(reader, 2):
        task = planned.pop((row["reviewer"], row["sequence"], row["case_id"], row["arm"]), None)
        if task is None or row["block"] != str(task["block"]):
            raise ValueError(f"Review sheet line {line}: not in the registered plan")
        if not (row["active_seconds"] or row["label"] or row["supported"]):
            skipped.add(task["block"])
            continue
        if (
            row["label"] not in LABELS | {"abandoned"}
            or row["supported"] not in ("yes", "no")
            or not re.fullmatch(r"[1-9][0-9]{0,5}", row["active_seconds"])
        ):
            raise ValueError(f"Review sheet line {line}: needs a time, an answer and yes or no")
        done.append((task["block"], row))
    if planned:
        raise ValueError("Review sheet: keep every planned row, even the ones not reached")
    last = max((block for block, _ in done), default=0)
    if skipped and min(skipped) <= last:
        raise ValueError("Review sheet: blocks must be finished in order, with no gaps")
    names = "case_id arm reviewer block sequence active_seconds label supported".split()
    return [{name: row[name] for name in names} for _, row in done]


def withhold(export: Any, seed: int) -> dict[str, list[dict[str, Any]]]:
    """Hide the processor result in extra cases, so 'unknown' is the right answer by design.

    The first cases in cases.csv are the fresh sample and stay exactly as drawn. Only cases
    after them are changed, so hiding records can't alter what the fresh sample looks like.
    """
    fresh, spare = export.cases[: export.size.timed], export.cases[export.size.timed :]
    known = {r["refund_id"] for r in export.refunds if r["outcome"]}
    usable = sorted(c["case_id"] for c in spare if c["refund_id"] in known)
    if len(usable) < export.size.withheld:
        raise ValueError(f"Add extra cases: {len(usable)} of {export.size.withheld} can be hidden")
    chosen = set(Random(seed).sample(usable, export.size.withheld))
    cases = fresh + [{**c, "stratum": WITHHELD} for c in spare if c["case_id"] in chosen]
    hidden = {c["refund_id"] for c in cases if c["stratum"] == WITHHELD}
    orders = {c["order_id"] for c in cases}
    kept = {c["case_id"] for c in fresh}
    labels = [
        dict(case_id=case, role=role, label=label)
        for case, roles in export.labels.items()
        if case in kept
        for role, label in roles.items()
    ]
    return {
        "refunds": [
            {**r, "outcome": None} if r["refund_id"] in hidden else r
            for r in export.refunds
            if r["order_id"] in orders
        ],
        "coverage": [r for r in export.coverage if r["order_id"] in orders],
        "cases": cases,
        "adjudications": labels
        + [dict(case_id=case, role="verified", label="unknown") for case in sorted(chosen)],
    }
