"""Stage 0: can this merchant's records support a test at all? Counts only, no findings."""

from __future__ import annotations

from collections import Counter
import csv
from pathlib import Path
from statistics import median
from typing import Any

from lab.pilot import design

YES_NO = "amount result approval history complete".split()
FIELDS = ["refund_ref", *YES_NO, "outcome", "confirmed_by", "review_minutes"]
# The team that issued the refund can't be the independent check on it.
INDEPENDENT = {"finance", "audit", "processor", "outside"}
NEED_COMPLETE = 0.8


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"Census columns must be exactly {','.join(FIELDS)}")
        rows = list(reader)
    for line, row in enumerate(rows, 2):
        minutes = row["review_minutes"]
        if (
            None in row
            or any(row[f] not in ("yes", "no") for f in YES_NO)
            or row["outcome"] not in ("violation", "clear", "unknown", "")
            or row["confirmed_by"] not in INDEPENDENT | {"support", ""}
            or (minutes and not minutes.isdecimal())
        ):
            raise ValueError(f"Census line {line}: unexpected value")
    if not rows or len({row["refund_ref"] for row in rows}) != len(rows):
        raise ValueError("Census: one row per refund, with a different reference each")
    return rows


def count(rows: list[dict[str, str]]) -> dict[str, Any]:
    confirmed = [r for r in rows if r["confirmed_by"] in INDEPENDENT and r["outcome"]]
    ready = [r for r in confirmed if all(r[f] == "yes" for f in YES_NO)]
    usable = Counter(r["outcome"] for r in ready)
    violations, clean = usable["violation"], usable["clear"]
    share = len(ready) / len(confirmed) if confirmed else 0.0
    fits = [n for n in (30, 59, 93, 181) if min(violations, clean) >= n]
    if min(violations, clean) < 30:
        decision, why = "stop", "Fewer than 30 usable violations or 30 usable clean refunds."
    elif share < NEED_COMPLETE:
        decision, why = "fix_records_first", "Under 80% of confirmed refunds have every record."
    elif fits[-1] < 59:
        decision, why = "timed_test_only", "Too few violations to show a miss rate under 5%."
    else:
        decision, why = "go", f"Enough for the {fits[-1]}-violation design."
    minutes = [int(r["review_minutes"]) for r in rows if r["review_minutes"]]
    return {
        "refunds": len(rows),
        "independently_confirmed": dict(Counter(r["outcome"] for r in confirmed)),
        "usable": {"violation": violations, "clear": clean, "unknown": usable["unknown"]},
        "confirmed_with_every_record": f"{len(ready)} of {len(confirmed)}",
        "missing_by_field": {f: sum(r[f] == "no" for r in rows) for f in YES_NO},
        "never_confirmed": len(rows) - len(confirmed),
        "median_review_minutes_today": median(minutes) if minutes else None,
        "largest_design_that_fits": fits[-1] if fits else None,
        "if_none_missed_true_rate_could_be": round(design.ceiling(0, violations), 3)
        if violations
        else None,
        "decision": decision,
        "because": why,
    }
