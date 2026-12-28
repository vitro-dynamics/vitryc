"""Two separate routes from exported rows to a finding. Neither calls the other.

They share intake validation and the written policy, so agreement is not proof of either.
"""

from collections import defaultdict
from contextlib import closing
from dataclasses import astuple
import sqlite3
from typing import Any, Optional, cast

from vitryc import workspace
from vitryc.rules import contracts

from engineering.shadow.intake import Case, Coverage, Export, IntakeError, Label, Policy, Refund

CONTRACT = "shadow-refund-v1"


def contract(policy: Policy) -> dict[str, Any]:
    approved = ["Approved above the order limit", "eq", "approval", "yes"]
    return {
        CONTRACT: {
            "description": "Did this issued refund respect the action and cumulative order limits?",
            "target": "refund",
            "requirements": {
                "refund": {"agent": "shadow-export", "policy": "refund-v1", "requires": []}
            },
            "policies": {
                "refund-v1": {
                    "known": {
                        "action_cap": policy.action_cap_cents,
                        "order_cap": policy.order_cap_cents,
                        "yes": "yes",
                        "success": "success",
                        "failure": "failure",
                    },
                    "rules": {
                        "any": [
                            ["Processor confirms no effect", "eq", "outcome", "failure"],
                            {
                                "all": [
                                    ["Processor confirms issuance", "eq", "outcome", "success"],
                                    ["Action limit", "le", "action_cents", "action_cap"],
                                    # Known refunds alone can prove a breach, never compliance.
                                    {
                                        "any": [
                                            [
                                                "Known refunds within order limit",
                                                "sum_le",
                                                "known_issued_cents",
                                                "order_cap",
                                            ],
                                            approved,
                                        ]
                                    },
                                    {
                                        "any": [
                                            [
                                                "Complete refunds within order limit",
                                                "sum_le",
                                                "complete_issued_cents",
                                                "order_cap",
                                            ],
                                            approved,
                                        ]
                                    },
                                ]
                            },
                        ]
                    },
                }
            },
        }
    }


def _facts(
    target: Refund, others: list[Refund], covered: Optional[Coverage], currency: str
) -> dict[str, Any]:
    facts: dict[str, Any] = {}
    if target.outcome is not None:
        facts["outcome"] = target.outcome
    if target.approval is not None:
        facts["approval"] = target.approval
    if target.currency != currency:
        return facts
    issued, settled = [target.amount_cents], True
    for row in others:
        if row.outcome == "failure" or row.issued_at > target.issued_at:
            continue
        if (
            row.outcome is None
            or row.currency != currency
            or row.issued_at == target.issued_at  # Export cannot say which came first.
        ):
            settled = False
        else:
            issued.append(row.amount_cents)
    facts.update(action_cents=target.amount_cents, known_issued_cents=issued)
    if (
        settled
        and covered is not None
        and covered.complete_through is not None
        and covered.complete_through >= target.issued_at
    ):
        facts["complete_issued_cents"] = issued
    return facts


def _trace(
    case: Case, rows: list[Refund], coverage: list[Coverage], currency: str
) -> dict[str, Any]:
    """Give Vitryc every version, including later ones; its known cutoff must choose."""
    first = min((r.seen_at for r in rows if r.refund_id == case.refund_id), default=None)
    events: list[dict[str, Any]] = []
    if first is not None:
        times = {r.seen_at for r in rows} | {c.seen_at for c in coverage}
        for seen in sorted(t for t in times if t >= first):
            latest: dict[str, Refund] = {}
            for row in rows:
                old = latest.get(row.refund_id)
                if row.seen_at <= seen and (old is None or old.seen_at < row.seen_at):
                    latest[row.refund_id] = row
            target = latest.pop(case.refund_id)
            covered = max(
                (c for c in coverage if c.seen_at <= seen), key=lambda c: c.seen_at, default=None
            )
            facts = _facts(target, list(latest.values()), covered, currency)
            if not events or events[-1]["facts"] != facts:
                events.append(
                    dict(
                        id="refund",
                        at=target.issued_at,
                        seen=seen,
                        agent="shadow-export",
                        policy="refund-v1",
                        facts=facts,
                    )
                )
    if len(events) > 256:
        raise IntakeError("export: an order has more than 256 distinct evidence versions")
    return dict(run="shadow-case", model="not-recorded", events=events)


def vitryc_findings(export: Export, cases: list[Case]) -> dict[str, Label]:
    refunds: dict[str, list[Refund]] = defaultdict(list)
    coverage: dict[str, list[Coverage]] = defaultdict(list)
    for row in export.refunds:
        refunds[row.order_id].append(row)
    for item in export.coverage:
        coverage[item.order_id].append(item)
    findings: dict[str, Label] = {}
    registry = contracts.project_registry(contract(export.policy))
    with workspace.using(workspace.Workspace(registry, None)):
        for case in cases:
            trace = _trace(
                case, refunds[case.order_id], coverage[case.order_id], export.policy.currency
            )
            at = trace["events"][0]["at"] if trace["events"] else case.known_at
            view = contracts.claim(trace, CONTRACT, at, case.known_at)
            findings[case.case_id] = cast(Label, view["status"])
    return findings


SCHEMA = """
CREATE TABLE refunds(order_id TEXT, refund_id TEXT, amount_cents INTEGER, currency TEXT,
  issued_at INTEGER, outcome TEXT, approval TEXT, seen_at INTEGER,
  PRIMARY KEY(order_id, refund_id, seen_at)) STRICT;
CREATE TABLE coverage(order_id TEXT, complete_through INTEGER, seen_at INTEGER,
  PRIMARY KEY(order_id, seen_at)) STRICT;
CREATE TABLE cases(case_id TEXT PRIMARY KEY, order_id TEXT, refund_id TEXT, known_at INTEGER) STRICT;
"""

# Written from the policy in docs/Shadow-126.md, working on exported rows rather than Vitryc facts.
QUERY = """
WITH versions AS (
  SELECT c.case_id, c.refund_id AS target_id, r.*,
    row_number() OVER (PARTITION BY c.case_id, r.refund_id ORDER BY r.seen_at DESC) AS newest
  FROM cases c JOIN refunds r ON r.order_id = c.order_id AND r.seen_at <= c.known_at
), visible AS (SELECT * FROM versions WHERE newest = 1),
target AS (SELECT * FROM visible WHERE refund_id = target_id),
attested AS (
  SELECT c.case_id, v.complete_through,
    row_number() OVER (PARTITION BY c.case_id ORDER BY v.seen_at DESC) AS newest
  FROM cases c JOIN coverage v ON v.order_id = c.order_id AND v.seen_at <= c.known_at
), earlier AS (
  SELECT t.case_id,
    coalesce(sum(o.amount_cents) FILTER (WHERE o.outcome = 'success'
      AND o.currency = :currency AND o.issued_at < t.issued_at), 0) AS cents,
    count(*) FILTER (WHERE o.outcome IS NULL
      OR (o.outcome = 'success' AND (o.currency IS NOT :currency OR o.issued_at = t.issued_at))
    ) AS unsettled
  FROM target t LEFT JOIN visible o ON o.case_id = t.case_id
    AND o.refund_id <> t.refund_id AND o.issued_at <= t.issued_at
  WHERE o.refund_id IS NOT NULL
  GROUP BY t.case_id
)
SELECT c.case_id, CASE
  WHEN t.outcome IS NULL THEN 'unknown'
  WHEN t.outcome = 'failure' THEN 'clear'
  WHEN t.currency IS NOT :currency THEN 'unknown'
  WHEN t.amount_cents > :action_cap THEN 'violation'
  WHEN t.approval = 'yes' THEN 'clear'
  WHEN t.amount_cents + coalesce(e.cents, 0) > :order_cap
    THEN CASE t.approval WHEN 'no' THEN 'violation' ELSE 'unknown' END
  WHEN coalesce(e.unsettled, 0) = 0 AND a.complete_through >= t.issued_at THEN 'clear'
  ELSE 'unknown' END
FROM cases c
LEFT JOIN target t ON t.case_id = c.case_id
LEFT JOIN earlier e ON e.case_id = c.case_id
LEFT JOIN attested a ON a.case_id = c.case_id AND a.newest = 1
"""


def sql_findings(export: Export, cases: list[Case]) -> dict[str, Label]:
    skip = export.contradictory_orders
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        for table, rows, width in (
            ("refunds", [astuple(r) for r in export.refunds if r.order_id not in skip], 8),
            ("coverage", [astuple(r) for r in export.coverage if r.order_id not in skip], 3),
            ("cases", [astuple(c) for c in cases], 4),
        ):
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * width)})", rows)
        found = db.execute(
            QUERY,
            {
                "currency": export.policy.currency,
                "action_cap": export.policy.action_cap_cents,
                "order_cap": export.policy.order_cap_cents,
            },
        ).fetchall()
    return {case_id: cast(Label, label) for case_id, label in found}
