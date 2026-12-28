"""Invented refunds and invented reviewers. Shows that the tools run; proves nothing else.

Every truth label is written down with its records, never computed by either method.
"""

from __future__ import annotations

from math import exp
from pathlib import Path
from random import Random
from typing import Any

from lab.pilot import engine, review_plan, score
from lab.pilot.intake import SCHEMA, WITHHELD, dump, load

START = 1_760_000_000
DAY = 86_400
POLICY = {"currency": "USD", "action_cap_cents": 7500, "order_cap_cents": 10000}
STRATA = {"known-violation": 140, "known-clean": 900, "never-checked": 8200}

CLEAR = ("single", "pair", "approved", "earlier-failed", "at-limit", "failed", "approval-fixed")
VIOLATION = ("too-large", "over-total", "approval-reversed", "later-success")
UNKNOWN = (
    "no-result",
    "no-approval",
    "no-history",
    "pending",
    "currency",
    "contradiction",
    "same-time",
)


class Book:
    def __init__(self, seed: int) -> None:
        self.rng = Random(seed)
        self.refunds: list[dict[str, Any]] = []
        self.coverage: list[dict[str, Any]] = []
        self.cases: list[dict[str, Any]] = []
        self.labels: list[dict[str, str]] = []
        self.truth: dict[str, str] = {}

    def add(self, kind: str, stratum: str) -> str:
        n = len(self.cases) + 1
        order, case = f"order-{n:04}", f"case-{n:04}"
        at = START + n * DAY + self.rng.randrange(DAY // 2)
        small = 100 * self.rng.randrange(20, 45)
        big = 100 * self.rng.randrange(60, 75)

        def row(name: str, issued: int, seen: int, cents: int | None, **other: Any) -> None:
            facts = dict(currency="USD", outcome="success", approval="no")
            facts.update(other)
            self.refunds.append(
                dict(
                    order_id=order,
                    refund_id=f"{order}-{name}",
                    issued_at=issued,
                    seen_at=seen,
                    amount_cents=cents,
                    **facts,
                )
            )

        first = at - 3 * DAY
        # One earlier refund and the sampled one; each kind changes a single thing.
        if kind == "single":
            row("b", at, at + 60, big)
        elif kind == "failed":
            row("b", at, at + 60, 9900, outcome="failure")
        elif kind == "too-large":
            row("b", at, at + 60, big + 1600, approval="yes")
        elif kind in ("pair", "at-limit"):
            row("a", first, first + 60, small)
            row("b", at, at + 60, 10000 - small if kind == "at-limit" and small >= 2500 else small)
        else:
            row("a", at if kind == "same-time" else first, at + 30, big, **{
                "earlier-failed": {"outcome": "failure"},
                "pending": {"outcome": None},
                "later-success": {"outcome": None},
                "currency": {"currency": "CAD"},
            }.get(kind, {}))  # fmt: skip
            row("b", at, at + 60, big, **{
                "approved": {"approval": "yes"},
                "approval-reversed": {"approval": "yes"},
                "no-result": {"outcome": None},
                "no-approval": {"approval": None},
            }.get(kind, {}))  # fmt: skip
        if kind == "approval-fixed":
            row("b", at, at + DAY, big, approval="yes")
        elif kind == "approval-reversed":
            row("b", at, at + DAY, big, approval="no")
        elif kind == "later-success":
            row("a", first, at + DAY, big)
        elif kind == "contradiction":
            row("b", at, at + 60, big, approval="yes")
        if kind != "no-history":
            self.coverage.append(
                dict(order_id=order, seen_at=at + 2 * DAY, complete_through=at + DAY)
            )
        else:  # Under the total limit on known records, but nobody vouches for the rest.
            for r in self.refunds:
                if r["order_id"] == order:
                    r["amount_cents"] = small
        self.cases.append(
            dict(
                case_id=case,
                order_id=order,
                refund_id=f"{order}-b",
                known_at=at + 7 * DAY,
                stratum=stratum,
            )
        )
        self.truth[case] = (
            "clear" if kind in CLEAR else "violation" if kind in VIOLATION else "unknown"
        )
        return case

    def label(self, case: str, role: str, value: str) -> None:
        self.labels.append(dict(case_id=case, role=role, label=value))

    def blind_pair(self, case: str, value: str | None = None) -> None:
        for role in ("reviewer_a", "reviewer_b"):
            self.label(case, role, value or self.truth[case])

    def wrong_record(self, case: str) -> None:
        """The export itself is wrong, so every method that reads it is wrong too."""
        for row in self.refunds:
            if row["refund_id"] == next(c for c in self.cases if c["case_id"] == case)["refund_id"]:
                if self.truth[case] == "violation":
                    row["amount_cents"], row["approval"] = 2000, "yes"
                else:
                    row["amount_cents"], row["outcome"] = 9000, "success"

    def save(self, folder: Path, stage: str, **more: Any) -> None:
        manifest = {
            "schema": SCHEMA,
            "evidence": "synthetic",
            "stage": stage,
            "size": "recommended",
            "nonce": f"{self.rng.getrandbits(256):064x}",
            "policy": POLICY,
            "strata": more.pop("strata"),
            "registered_cases": len(self.cases),
        }
        dump(
            folder,
            manifest,
            refunds=self.refunds,
            coverage=self.coverage,
            cases=self.cases,
            adjudications=self.labels,
            **more,
        )


def past(folder: Path, *, bad_records: int = 1, seed: int = 41) -> None:
    """Stage 1. Three wrong labels, one unsettled case and some wrong source records."""
    book, rng = Book(seed), Random(seed)
    violations = [book.add(VIOLATION[i % 4], "known-violation") for i in range(93)]
    clean = [book.add(CLEAR[i % 7], "known-clean") for i in range(93)]
    kinds = ["over-total"] * 2 + list(UNKNOWN) * 2 + [CLEAR[i % 7] for i in range(44)]
    unchecked = [book.add(kind, "never-checked") for kind in rng.sample(kinds, len(kinds))]
    for case in violations[:bad_records] + clean[:1]:
        book.wrong_record(case)
    wrong = {violations[-1]: "clear", clean[-1]: "violation", clean[-2]: "violation"}
    for case in violations + clean:
        book.label(case, "verified", wrong.get(case, book.truth[case]))
    for number, case in enumerate(unchecked):
        if number == 0:  # Two reviewers disagree and nobody can settle it.
            book.label(case, "reviewer_a", "clear")
            book.label(case, "reviewer_b", "unknown")
        else:
            book.blind_pair(case)
    draft = folder / "before-recheck"
    book.save(draft, "past", strata=STRATA)
    for case in score.recheck(load(draft), seed):
        book.label(case, "recheck", book.truth[case])
    book.save(folder / "export", "past", strata=STRATA)


# (chance of an answer that can't be defended on a fresh case, and with a record withheld)
REVIEWER = {"current": (0.12, 0.45), "sql": (0.04, 0.06), "vitryc": (0.04, 0.05)}


def fresh(folder: Path, speed: dict[str, float], *, careless: float = 0.0, seed: int = 42) -> None:
    """Stage 2 with invented review times: `speed` is each method's typical minutes."""
    book, rng = Book(seed), Random(seed)
    gaps = ["no-result", "no-approval", "pending", "same-time", "currency"]
    kinds = [*VIOLATION] * 2 + gaps + [*CLEAR] * 7
    # The first 60 are the fresh sample. The next 40 are spares for hiding records.
    for kind in rng.sample(kinds, 60) + rng.choices(CLEAR + VIOLATION, k=40):
        book.blind_pair(book.add(kind, "exceptions"))
    folder.mkdir(mode=0o700, parents=True)
    book.save(folder / "before-withholding", "fresh", strata={"exceptions": 400})
    changed = review_plan.withhold(load(folder / "before-withholding"), seed)
    book.refunds, book.coverage = changed["refunds"], changed["coverage"]
    book.cases, book.labels = changed["cases"], changed["adjudications"]
    hidden = {c["case_id"] for c in book.cases if c["stratum"] == WITHHELD}
    truth = {**book.truth, **dict.fromkeys(hidden, "unknown")}
    reviewers = ["rev-1", "rev-2", "rev-3"]
    pace = dict(zip(reviewers, (0.8, 1.0, 1.3)))
    difficulty = {c: rng.gauss(0, 0.5) for c in truth}
    tasks = review_plan.plan(book.cases, reviewers, seed)
    for task in tasks:
        case, arm = task["case_id"], task["arm"]
        chance = REVIEWER[arm][case in hidden] + (careless if arm == "vitryc" else 0)
        failed = rng.random() < chance
        wrong = "clear" if truth[case] == "unknown" else "unknown"
        minutes = speed[arm] * pace[task["reviewer"]] * exp(difficulty[case] + rng.gauss(0, 0.45))
        task.update(
            active_seconds=min(1800, max(30, round(60 * minutes))),
            label=wrong if failed else truth[case],
            supported="no" if failed else "yes",
        )
    text = review_plan.sheet(tasks)
    blank = review_plan.plan(book.cases, reviewers, seed)
    rows = review_plan.collect(text, blank)
    book.save(folder / "export", "fresh", strata={"exceptions": 400}, reviews=rows)


SCENARIOS = {
    "past-holds": lambda f: past(f),
    "past-bad-records": lambda f: past(f, bad_records=5),
    "fresh-vitryc-faster": lambda f: fresh(f, dict(current=9, sql=8, vitryc=4)),
    "fresh-vitryc-careless": lambda f: fresh(f, dict(current=9, sql=8, vitryc=2), careless=0.2),
    "fresh-sql-wins": lambda f: fresh(f, dict(current=9, sql=3.5, vitryc=5)),
    "fresh-tie": lambda f: fresh(f, dict(current=9, sql=5, vitryc=5)),
}


def build(folder: Path) -> dict[str, dict[str, Any]]:
    results = {}
    for name, make in SCENARIOS.items():
        make(folder / name)
        export = load(folder / name / "export")
        results[name] = score.score(export)
        engine.save(export, folder / name / "studio")
    return results
