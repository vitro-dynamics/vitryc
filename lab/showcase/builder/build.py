"""Build the standalone refund rule builder. Expected findings come from Core; nothing is installed."""

from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Optional, TypedDict

from showcase.build import compile_page
from vitryc import Vitryc
from lab.studies import value_split

HERE = Path(__file__).resolve().parent
Facts = dict[str, Any]


class Vector(TypedDict):
    contract: str
    facts: Facts
    status: str
    next: list[str]


def trace(facts: Facts) -> dict[str, Any]:
    """The single reviewer join that both the example and the generated contracts expect."""
    event = dict(
        id="decision", at=10, seen=11, agent="reviewer-join", policy="issued-v1", facts=facts
    )
    return dict(run="fictional-order-42:refund", model="rule-builder", events=[event])


def facts(case: dict[str, Any]) -> Facts:
    """An incomplete history stays absent. Never pass a partial list as the order total."""
    result: Facts = {"action_cents": case["action"]}
    if case["outcome"] is not None:
        result["outcome"] = case["outcome"]
    if case["outcome"] == "success" and case["prior"] is not None:
        result["complete_issued_cents"] = [*case["prior"], case["action"]]
    return result | {f"{role}_approval": answer for role, answer in case["approvals"].items()}


def _grid(roles: tuple[str, ...], totals: tuple[Optional[int], ...]) -> list[Facts]:
    rows = []
    for outcome, total, *answers in product(
        ("success", "failure", None), totals, *[("yes", "no", None)] * len(roles)
    ):
        for action in (3000, 12000) if outcome == "success" else (3000,):
            row: Facts = {"action_cents": action}
            if outcome:
                row["outcome"] = outcome
            if total is not None:
                row["complete_issued_cents"] = [total]
            rows.append(row | {k: v for k, v in zip(roles, answers) if v})
    return rows


def fixtures() -> dict[str, Any]:
    example = json.loads((HERE / "example.json").read_text(encoding="utf-8"))
    (baseline,) = example["contracts"]
    contracts = {**example["contracts"], **value_split.SPEC}
    # Each limit is tested exactly at its boundary and one cent above it.
    grids = {
        baseline: _grid(
            ("team_lead_approval", "finance_approval"),
            (None, 5000, 5001, 20000, 20001, 50000, 50001),
        )
        + [facts(case) for case in example["cases"]],
        value_split.KEY: _grid(("approval",), (None, 5000, 5001)),
    }
    vectors = []
    with TemporaryDirectory() as tmp:
        (Path(tmp) / "contracts.json").write_text(json.dumps(contracts), encoding="utf-8")
        core = Vitryc(tmp)
        for key, rows in grids.items():
            for row in rows:
                finding = core.verify(trace(row), contract=key, at=10, known=11)
                needed = finding["events"][0]["local"]["next"]
                vectors.append(
                    Vector(contract=key, facts=row, status=finding["status"], next=needed)
                )
    return dict(baseline=baseline, contracts=contracts, cases=example["cases"], vectors=vectors)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    page = compile_page(HERE, fixtures())
    with args.output.open("x", encoding="utf-8") as f:
        f.write(page)
