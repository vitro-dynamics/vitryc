"""Invented records. Labels are written by hand here, never computed by either route.

Some scenarios contain wrong source data on purpose, so both routes miss or falsely flag a refund.
"""

import csv
import json
from pathlib import Path
from typing import NamedTuple

from engineering.shadow.intake import COLUMNS, SCHEMA

START, HOUR, DAY = 1_790_000_000, 3600, 86400
REPEATS = 3


class R(NamedTuple):
    """One exported version of a refund. Times are hours after the order's start."""

    refund: str
    cents: int
    issued: int
    outcome: str = "success"
    approval: str = "no"
    seen: int = 0  # Zero means one hour after issue.
    currency: str = "USD"


class C(NamedTuple):
    refund: str
    known: int
    label: str
    second: str = ""  # The second reviewer's label, when it differs.
    resolved: str = ""


class Scenario(NamedTuple):
    refunds: tuple[R, ...]
    cases: tuple[C, ...]
    covered: tuple[tuple[int, int], ...] = ((48, 49),)  # complete through, seen


# Policy: 7,500 cents for one refund, 10,000 cents per order unless approved.
SCENARIOS = {
    "one small refund": Scenario((R("a", 2400, 5),), (C("a", 60, "clear"),)),
    "two refunds within the order limit": Scenario(
        (R("a", 3100, 5), R("b", 4200, 20)), (C("b", 60, "clear"),)
    ),
    "second refund exceeds the order limit": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20)), (C("b", 60, "violation"),)
    ),
    "third refund exceeds the order limit": Scenario(
        (R("a", 3600, 5), R("b", 3500, 20), R("c", 3900, 30)),
        (C("b", 60, "clear"), C("c", 60, "violation")),
    ),
    "approved above the order limit": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20, approval="yes")), (C("b", 60, "clear"),)
    ),
    "single refund exceeds the action limit": Scenario(
        (R("a", 8300, 5),), (C("a", 60, "violation"),)
    ),
    "approval missing, then recorded": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20, approval=""), R("b", 4900, 20, approval="yes", seen=70)),
        (C("b", 60, "unknown"), C("b", 80, "clear")),
    ),
    "earlier refund later reported failed": Scenario(
        (R("a", 6200, 5), R("a", 6200, 5, "failure", seen=70), R("b", 4900, 20)),
        (C("b", 60, "violation"), C("b", 80, "clear")),
    ),
    "refund failed at the processor": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20, "failure")), (C("b", 60, "clear"),)
    ),
    "processor result pending": Scenario(
        (R("a", 2200, 5), R("b", 3900, 20, "")), (C("b", 60, "unknown"),)
    ),
    "history not attested": Scenario(
        (R("a", 2200, 5), R("b", 3900, 20)), (C("b", 60, "unknown"),), ()
    ),
    "history not attested but known refunds exceed the limit": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20)), (C("b", 60, "violation"),), ((10, 11),)
    ),
    "earlier refund in another currency": Scenario(
        (R("a", 2200, 5, currency="CAD"), R("b", 3900, 20)), (C("b", 60, "unknown"),)
    ),
    "same issue time": Scenario((R("a", 6200, 20), R("b", 4900, 20)), (C("b", 60, "unknown"),)),
    # Source data is wrong. Reviewers used the merchant's own records and saw the truth.
    "store credit missing from a history marked complete": Scenario(
        (R("a", 2200, 5), R("b", 4900, 20)), (C("b", 60, "violation"),)
    ),
    "approval given by email but exported as no": Scenario(
        (R("a", 6200, 5), R("b", 4900, 20)), (C("b", 60, "clear", "violation", "clear"),)
    ),
    "reviewers never settled it": Scenario(
        (R("a", 5200, 5), R("b", 5100, 20)), (C("b", 60, "violation", "unknown"),)
    ),
    "two exports disagree about the amount": Scenario(
        (R("a", 6200, 5), R("a", 2600, 5), R("b", 4900, 20)), (C("b", 60, "unknown"),)
    ),
    "refund absent from the export": Scenario((R("a", 2200, 5),), (C("b", 60, "clear"),)),
}


def _write(path: Path, name: str, rows: list[tuple[object, ...]]) -> None:
    with (path / name).open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS[name])
        writer.writerows(rows)


def write(directory: Path) -> None:
    """Create a new synthetic export. There is no review timing because none was measured."""
    directory.mkdir(parents=True, exist_ok=False)
    refunds: list[tuple[object, ...]] = []
    coverage: list[tuple[object, ...]] = []
    cases: list[tuple[object, ...]] = []
    labels: list[tuple[object, ...]] = []
    for repeat in range(REPEATS):
        for number, scenario in enumerate(SCENARIOS.values()):
            index = repeat * len(SCENARIOS) + number + 1
            order, start = f"order-{index:03}", START + index * DAY
            for r in scenario.refunds:
                refunds.append(
                    (
                        order,
                        f"{order}-{r.refund}",
                        r.cents + repeat * 137,
                        r.currency,
                        start + r.issued * HOUR,
                        r.outcome,
                        r.approval,
                        start + (r.seen or r.issued + 1) * HOUR,
                    )
                )
            for through, seen in scenario.covered:
                coverage.append((order, start + through * HOUR, start + seen * HOUR))
            for c in scenario.cases:
                key = f"case-{len(cases) + 1:03}"
                cases.append((key, order, f"{order}-{c.refund}", start + c.known * HOUR))
                labels.append((key, "reviewer_a", c.label, "yes"))
                labels.append((key, "reviewer_b", c.second or c.label, "yes"))
                if c.resolved:
                    labels.append((key, "resolver", c.resolved, "yes"))
    manifest = {
        "schema": SCHEMA,
        "evidence": "synthetic",
        "sampling": "constructed",
        "registered_cases": len(cases),
        "nonce": "0" * 32,
        "policy": {"currency": "USD", "action_cap_cents": 7500, "order_cap_cents": 10000},
        "authorization": None,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    _write(directory, "refunds.csv", refunds)
    _write(directory, "coverage.csv", coverage)
    _write(directory, "cases.csv", cases)
    _write(directory, "adjudications.csv", labels)
