"""Assign and collect the timed reviews in a Vitryc pilot. Python 3.9+, no packages or network.

python -B review_plan.py plan CASES.csv --reviewers rev-1 rev-2 --seed 129 --out sheet.csv
python -B review_plan.py collect sheet.csv --cases CASES.csv --out reviews.csv

CASES.csv is the shadow export's cases.csv. Both outputs hold case IDs, so keep them private.
"""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys
from typing import Optional

MIN_CASES = 30
ARMS = ("baseline", "vitryc")
LABELS = ("clear", "violation", "unknown", "abandoned")
CASES = ("case_id", "order_id", "refund_id", "known_at")
SHEET = ("reviewer", "position", "sequence", "case_id", "arm", "active_seconds", "label")
REVIEWS = ("case_id", "arm", "reviewer", "position", "active_seconds", "label")
_ID = re.compile(r"[A-Za-z0-9._:#-]{1,64}")
_WHOLE = re.compile(r"0|[1-9][0-9]{0,14}")


class PlanError(ValueError):
    """The input cannot give a fair comparison. The message never repeats a record."""


@dataclass(frozen=True)
class Task:
    reviewer: str
    position: int  # 1 or 2: the case's first or second review, and so the session.
    sequence: int  # Order within that reviewer's session.
    case_id: str
    arm: str


def read(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            header, *body = list(csv.reader(file, strict=True)) or [[]]
    except (UnicodeDecodeError, csv.Error):
        raise PlanError(f"{path.name}: expected UTF-8 CSV") from None
    if tuple(header) != columns or any(len(row) != len(columns) for row in body):
        raise PlanError(f"{path.name}: columns must be exactly {','.join(columns)}")
    return [dict(zip(columns, row)) for row in body]


def case_ids(path: Path) -> list[str]:
    rows = read(path, CASES)
    ids = [row["case_id"] for row in rows]
    if not all(_ID.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
        raise PlanError("cases: case_id must be a unique pseudonym (letters, digits, . _ : # -)")
    if len({row["order_id"] for row in rows}) != len(rows):
        raise PlanError("cases: use one case per order, or the first review coaches the second")
    if len(ids) < MIN_CASES or len(ids) % 2:
        raise PlanError(f"cases: register an even number of cases, at least {MIN_CASES}")
    return ids


def plan(ids: list[str], reviewers: tuple[str, str], seed: int) -> list[Task]:
    """Both reviewers see every case once. Each uses each method on half of the cases."""
    if len(set(reviewers)) != 2 or not all(_ID.fullmatch(r) for r in reviewers):
        raise PlanError("reviewers: give two different pseudonyms")
    rng = random.Random(seed)
    order = sorted(ids)  # The export's row order must not affect the assignment.
    rng.shuffle(order)
    sessions: dict[tuple[str, int], list[tuple[str, str]]] = {}
    for n, case_id in enumerate(order):
        first = reviewers if n % 4 < 2 else reviewers[::-1]
        arms = ARMS if n % 2 == 0 else ARMS[::-1]
        for position, (reviewer, arm) in enumerate(zip(first, arms), 1):
            sessions.setdefault((reviewer, position), []).append((case_id, arm))
    tasks = []
    for (reviewer, position), work in sorted(sessions.items()):
        rng.shuffle(work)
        tasks += [Task(reviewer, position, n, *item) for n, item in enumerate(work, 1)]
    return tasks


def collect(sheet: list[dict[str, str]], ids: list[str]) -> list[dict[str, str]]:
    """Check a completed sheet. Abandoned reviews stay in; blanks are refused."""
    by_case: dict[str, list[dict[str, str]]] = {i: [] for i in ids}
    for line, row in enumerate(sheet, 2):
        where = f"sheet line {line}"
        if row["case_id"] not in by_case:
            raise PlanError(f"{where}: case is not registered")
        if row["label"] not in LABELS:
            raise PlanError(f"{where}: label must be {', '.join(LABELS)}")
        if not _WHOLE.fullmatch(row["active_seconds"]) or (
            row["active_seconds"] == "0" and row["label"] != "abandoned"
        ):
            raise PlanError(f"{where}: active_seconds must be a positive whole number")
        by_case[row["case_id"]].append(row)
    for rows in by_case.values():
        if (
            len(rows) != 2
            or {r["arm"] for r in rows} != set(ARMS)
            or {r["position"] for r in rows} != {"1", "2"}
            or rows[0]["reviewer"] == rows[1]["reviewer"]
        ):
            raise PlanError("sheet: each case needs both methods, from two different reviewers")
    return [{c: row[c] for c in REVIEWS} for i in ids for row in by_case[i]]


def write(path: Path, columns: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    """Owner-only, never replaces a file and never lands in a Git repository."""
    if any((parent / ".git").exists() for parent in path.resolve().parents):
        raise PlanError("output: choose a private path outside any Git repository")
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(file, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("plan", help="write a blank, counterbalanced review sheet")
    make.add_argument("cases", type=Path)
    make.add_argument("--reviewers", nargs=2, required=True, metavar=("FIRST", "SECOND"))
    make.add_argument("--seed", type=int, required=True, help="record it before labels exist")
    make.add_argument("--out", type=Path, required=True)
    take = commands.add_parser("collect", help="turn a completed sheet into reviews.csv")
    take.add_argument("sheet", type=Path)
    take.add_argument("--cases", type=Path, required=True)
    take.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            first, second = args.reviewers
            tasks = plan(case_ids(args.cases), (first, second), args.seed)
            blank = {"active_seconds": "", "label": ""}
            rows = [{**{k: str(v) for k, v in vars(t).items()}, **blank} for t in tasks]
            write(args.out, SHEET, rows)
            summary = {
                "cases": len(tasks) // 2,
                "reviews": len(tasks),
                "seed": args.seed,
                "cases_sha256": hashlib.sha256(args.cases.read_bytes()).hexdigest(),
            }
        else:
            rows = collect(read(args.sheet, SHEET), case_ids(args.cases))
            write(args.out, REVIEWS, rows)
            summary = {"reviews": len(rows), **Counter(row["label"] for row in rows)}
    except (PlanError, OSError) as exc:
        reason = exc.strerror if isinstance(exc, OSError) else str(exc)
        print(f"error: {reason}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
