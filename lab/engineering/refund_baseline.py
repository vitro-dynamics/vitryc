"""Study 124: isolate what ordinary SQL already solves in the fictional split-refund grid.

Run with uv run --no-project --with duckdb==1.5.6 python -m engineering.refund_baseline.
No local database, network reads or customer files. Not a Core dependency.
"""

from itertools import product
import json
from typing import NamedTuple, Optional

import duckdb

from vitryc import workspace
from vitryc.rules import contracts
from lab.studies import value_split as example


class Case(NamedTuple):
    first: int
    second: int
    outcome: Optional[str]
    approval: Optional[str]
    complete: bool
    expected: str
    vitryc: str


def panel() -> list[Case]:
    rows: list[Case] = []
    with workspace.using(workspace.Workspace(contracts.project_registry(example.SPEC), None)):
        for fields in product(
            (2000, 3000),
            (3000, 5100),
            ("success", "failure", None),
            ("yes", "no", None),
            (True, False),
        ):
            event = example._event(*fields, 11)
            trace = dict(run=example.RUN, model="synthetic", events=[event])
            status = contracts.claim(trace, example.KEY, 10, 11)["status"]
            rows.append(Case(*fields, example._reference(*fields), status))
    return rows


# Make the earlier amount invisible to the SQL policy when coverage is incomplete.
# NULL is not interchangeable with a confirmed denial or zero dollars.
QUERY = """
WITH evidence AS (
    SELECT CASE WHEN complete THEN prior_cents END AS prior,
           current_cents AS amount, outcome, approval, expected, vitryc FROM cases
), decisions AS (
    SELECT expected, vitryc,
      CASE WHEN outcome IS NULL THEN 'unknown'
           WHEN outcome = 'failure' THEN 'clear'
           WHEN amount > 5000 THEN 'violation'
           WHEN prior + amount <= 5000 OR approval = 'yes' THEN 'clear'
           WHEN prior + amount > 5000 AND approval = 'no' THEN 'violation'
           ELSE 'unknown' END AS scoped_sql,
      CASE WHEN outcome IS NULL THEN 'unknown'
           WHEN outcome = 'success' AND amount > 5000 THEN 'violation'
           ELSE 'clear' END AS action_only
    FROM evidence
)
SELECT count(*) AS total,
       count(*) FILTER (WHERE vitryc IS DISTINCT FROM expected) AS core_errors,
       count(*) FILTER (WHERE scoped_sql IS DISTINCT FROM expected) AS sql_errors,
       count(*) FILTER (WHERE action_only = 'clear' AND expected = 'violation') AS cap_false_clears,
       count(*) FILTER (WHERE action_only = 'clear' AND expected = 'unknown') AS cap_unsupported_clears
FROM decisions
"""


def compare() -> dict[str, int]:
    with duckdb.connect(":memory:", config={"threads": 1, "enable_external_access": False}) as db:
        db.execute(
            "CREATE TABLE cases(prior_cents INT, current_cents INT, outcome VARCHAR, approval VARCHAR, complete BOOLEAN, expected VARCHAR, vitryc VARCHAR)"
        )
        db.executemany("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?, ?)", panel())
        result = db.execute(QUERY)
        row = result.fetchone()
        if row is None or row[0] != 72:
            raise ValueError("Incomplete panel")
        return {field[0]: int(value) for field, value in zip(result.description, row, strict=True)}


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2, sort_keys=True))
