"""An as-of refund review in SQLite. No adjudications are used to make decisions."""

import argparse
import csv
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from itertools import groupby
from operator import itemgetter
from pathlib import Path

# Bind :case_id to NULL for the whole sample. Set :detail to 0 for one row per
# case, 1 to attach the source rows used by the printable worksheet.
QUERY = """
WITH sample AS (
    SELECT * FROM cases WHERE :case_id IS NULL OR case_id = :case_id
),
-- Filter BEFORE deduplication, checking for conflicts, or taking the latest version.
visible AS (
    SELECT c.case_id, c.known_at, r.*, count(*) - 1 AS duplicates
    FROM sample c JOIN refunds r ON r.order_id = c.order_id AND r.seen_at <= c.known_at
    GROUP BY c.case_id, r.order_id, r.refund_id, r.amount_cents, r.currency,
             r.issued_at, r.outcome, r.approval, r.seen_at
),
versions AS (
    SELECT v.*,
           row_number() OVER (refund ORDER BY seen_at DESC) AS version,
           count(*) OVER (PARTITION BY case_id, refund_id, seen_at) AS variants,
           min(issued_at) OVER refund <> max(issued_at) OVER refund AS moved,
           (SELECT min(x.seen_at) FROM refunds x
            WHERE x.refund_id = v.refund_id AND x.order_id <> v.order_id
              AND x.seen_at <= v.known_at) AS other_seen
    FROM visible v WINDOW refund AS (PARTITION BY case_id, refund_id)
),
-- An attestation must reach the issue time, not the (usually later) review cutoff.
attestations AS (
    SELECT c.case_id, h.complete_through, h.seen_at AS attested_at,
           sum(count(*) - 1) OVER (PARTITION BY c.case_id) AS coverage_duplicates,
           row_number() OVER (PARTITION BY c.case_id
                              ORDER BY h.complete_through DESC, h.seen_at) AS best
    FROM sample c JOIN coverage h ON h.order_id = c.order_id AND h.seen_at <= c.known_at
    GROUP BY c.case_id, h.complete_through, h.seen_at
),
target AS (
    SELECT c.*, a.issued_at AS issued, a.amount_cents AS amount, a.currency AS unit,
           a.outcome AS result, a.approval AS approved, h.complete_through, h.attested_at,
           h.coverage_duplicates,
           CASE WHEN a.issued_at <= c.known_at THEN
               CASE WHEN a.outcome = 'failure' THEN 0
                    WHEN a.outcome = 'success' AND a.currency = :currency THEN a.amount_cents
               END
           END AS posted
    FROM sample c
    LEFT JOIN versions a ON a.case_id = c.case_id AND a.refund_id = c.refund_id
                         AND a.version = 1
    LEFT JOIN attestations h ON h.case_id = c.case_id AND h.best = 1
),
-- Keep bad records even when superseded or later in issue order: a conflict
-- anywhere on the visible order disqualifies it. Never break issue ties by ID.
ledger AS (
    SELECT v.*, v.refund_id = t.refund_id AS is_target,
           CASE WHEN variants > 1 THEN 'Conflicting versions at the same seen time.'
                WHEN moved THEN 'The issue time changed between versions.'
                WHEN other_seen IS NOT NULL THEN 'One refund appears on two orders.'
           END AS conflict,
           CASE WHEN v.refund_id <> t.refund_id AND (issued_at > t.issued OR t.issued IS NULL)
                     THEN 'later'
                WHEN version > 1 THEN 'replaced'
                WHEN v.refund_id = t.refund_id THEN 'target'
                WHEN issued_at IS NULL THEN 'issue time missing'
                WHEN outcome = 'failure' THEN 'failed'
                WHEN issued_at = t.issued THEN 'tied with A'
                WHEN outcome IS NULL THEN 'result missing'
                WHEN currency IS NULL THEN 'currency missing'
                WHEN currency <> :currency THEN 'other currency'
                WHEN amount_cents IS NULL THEN 'amount missing'
                ELSE 'earlier'
           END AS role,
           sum(version = 1) OVER (PARTITION BY v.case_id, issued_at) AS simultaneous
    FROM versions v JOIN target t USING (case_id)
),
-- Only certain earlier successes count. Gaps block a clearance under rule 7,
-- but cannot undo an overage already proved by this lower bound (rule 6).
history AS (
    SELECT case_id, min(conflict) AS problem, sum(duplicates) AS refund_duplicates,
           sum(CASE WHEN role = 'earlier' THEN amount_cents ELSE 0 END) AS prior,
           min(CASE WHEN role IN ('replaced', 'later', 'target') THEN NULL
                    WHEN role = 'tied with A' THEN 'Need the issue sequence at A’s timestamp.'
                    WHEN role = 'other currency' THEN 'Earlier refund outside policy currency.'
                    WHEN role NOT IN ('failed', 'earlier') THEN 'Earlier refund: ' || role || '.'
               END) AS gap
    FROM ledger GROUP BY case_id
),
-- First matching policy line wins. Approval only exempts the order limit.
decision AS (
    SELECT t.*, problem, gap, coalesce(prior, 0) AS earlier_cents,
           coalesce(refund_duplicates, 0) + coalesce(coverage_duplicates, 0) AS duplicates,
           CASE WHEN problem IS NOT NULL THEN 'hold'
                WHEN issued IS NULL OR issued > known_at THEN '1a'
                WHEN result IS NULL THEN '1b'
                WHEN result = 'failure' THEN '2'
                WHEN unit IS NULL THEN '3a'
                WHEN unit <> :currency THEN '3b'
                WHEN amount IS NULL THEN '4?'
                WHEN amount > :action_cap_cents THEN '4'
                WHEN approved = 'yes' THEN '5'
                WHEN amount + prior > :order_cap_cents AND approved = 'no' THEN '6a'
                WHEN amount + prior > :order_cap_cents THEN '6b'
                WHEN complete_through >= issued AND gap IS NULL THEN '7'
                ELSE '8'
           END AS rule
    FROM target t LEFT JOIN history USING (case_id)
),
policy(rule, finding, explanation) AS (VALUES
    ('hold', 'unknown',   NULL),
    ('1a',   'unknown',   'Need A’s refund record with an issue time by the cutoff.'),
    ('1b',   'unknown',   'Need A’s processor result: success or failure.'),
    ('2',    'clear',     'A failed. No money was issued.'),
    ('3a',   'unknown',   'Need the currency on A’s processor record.'),
    ('3b',   'unknown',   'A is outside the policy currency. No conversion assumed.'),
    ('4?',   'unknown',   'Need A’s amount to test the per-refund limit.'),
    ('4',    'violation', 'A exceeds the per-refund limit, even with approval.'),
    ('5',    'clear',     'A is within the per-refund limit. Approval waives the order limit.'),
    ('6a',   'violation', 'The known total exceeds the order limit. Approval: no.'),
    ('6b',   'unknown',   'Over the order limit. Need A’s approval record: yes or no.'),
    ('7',    'clear',     'Within both limits. Complete, settled history through A.'),
    ('8',    'unknown',   NULL)
)
SELECT d.*, p.finding,
       coalesce(problem, explanation, gap, 'Need history attested complete through A.') AS reason,
       l.refund_id AS item, l.is_target, l.issued_at, l.seen_at, l.amount_cents,
       l.currency, l.outcome, l.approval, l.role, l.conflict, l.other_seen,
       l.simultaneous,
       -- RANGE gives tied earlier rows the same subtotal, not an invented sequence.
       CASE WHEN problem IS NOT NULL OR rule = '1a' THEN NULL
            WHEN l.role = 'target' THEN earlier_cents + posted
            WHEN l.role IN ('earlier', 'failed') THEN
                sum(CASE WHEN l.role = 'earlier' THEN l.amount_cents ELSE 0 END)
                OVER (PARTITION BY d.case_id ORDER BY l.issued_at
                      RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
       END AS running
FROM decision d JOIN policy p USING (rule)
LEFT JOIN ledger l ON :detail AND l.case_id = d.case_id
                  AND (l.role <> 'later' OR l.conflict IS NOT NULL)
ORDER BY d.case_id, l.issued_at, l.is_target, l.refund_id, l.seen_at, l.amount_cents
"""

_COLUMNS = {
    "refunds": "order_id refund_id amount_cents currency issued_at outcome approval seen_at",
    "coverage": "order_id complete_through seen_at",
    "cases": "case_id order_id refund_id known_at",
}


def _in_git(path: Path) -> bool:
    path = path.resolve()
    return any(
        (p / ".git").exists() or ((p / "HEAD").is_file() and (p / "objects").is_dir())
        for p in (path, *path.parents)
    )


def _manifest(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["evidence"] == "authorized_export":
        grant = manifest.get("authorization") or {}
        if (
            _in_git(directory)
            or not grant.get("reference")
            or grant.get("purpose") != "offline_shadow_evaluation"
            or datetime.strptime(grant["expires_on"], "%Y-%m-%d").date()
            < datetime.now(timezone.utc).date()
        ):
            raise ValueError("Authorized exports require a current grant and non-Git storage")
    elif manifest["evidence"] != "synthetic":
        raise ValueError("Unknown evidence type")
    return manifest


def _rows(file, table):
    reader = csv.reader(file, strict=True)
    columns = _COLUMNS[table].split()
    header = next(reader)
    if header != columns and not (table == "cases" and header == [*columns, "stratum"]):
        raise ValueError(f"Unexpected columns in {table}.csv")
    for row in reader:
        if len(row) != len(header):
            raise ValueError(f"Bad row in {table}.csv at line {reader.line_num}")
        values = []
        for key, value in zip(columns, row):
            if key.endswith("_id") and not re.fullmatch(r"[^@\s/\\]+", value):
                raise ValueError(f"Invalid {key}")
            if value and key.endswith(("_at", "_cents", "_through")):
                value = int(value)
            values.append(value if value != "" else None)
        yield values


def open_export(directory: Path) -> sqlite3.Connection:
    """Load only the three evidence tables; also honor a supplied export manifest."""
    manifest = _manifest(directory) if (directory / "manifest.json").exists() else None
    allowed = {"manifest.json", "adjudications.csv", "reviews.csv", *(f"{t}.csv" for t in _COLUMNS)}
    if any(p.name not in allowed for p in directory.iterdir()):
        raise ValueError("Unexpected file in export directory")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE cases(case_id TEXT PRIMARY KEY, order_id TEXT, refund_id TEXT,
                               known_at INTEGER NOT NULL);
            CREATE TABLE refunds(order_id TEXT, refund_id TEXT,
                                 amount_cents INTEGER CHECK(amount_cents >= 0),
                                 currency TEXT CHECK(currency GLOB '[A-Z][A-Z][A-Z]'),
                                 issued_at INTEGER,
                                 outcome TEXT CHECK(outcome IN ('success','failure')),
                                 approval TEXT CHECK(approval IN ('yes','no')),
                                 seen_at INTEGER NOT NULL);
            CREATE TABLE coverage(order_id TEXT, complete_through INTEGER NOT NULL,
                                  seen_at INTEGER NOT NULL);
            CREATE INDEX by_order ON refunds(order_id, seen_at);
            CREATE INDEX by_refund ON refunds(refund_id, seen_at);
            CREATE INDEX by_history ON coverage(order_id, seen_at);
        """)
        for table, names in _COLUMNS.items():
            with (directory / f"{table}.csv").open(encoding="utf-8-sig", newline="") as f:
                marks = ",".join("?" for _ in names.split())
                db.executemany(f"INSERT INTO {table} VALUES ({marks})", _rows(f, table))
        count = db.execute("SELECT count(*) FROM cases").fetchone()[0]
        if manifest and count != manifest["registered_cases"]:
            raise ValueError("Case count differs from registered_cases")
        db.commit()
        return db
    except Exception:
        db.close()
        raise


def _query(db, currency, action_cap_cents, order_cap_cents, case_id=None, *, detail=False):
    if not re.fullmatch("[A-Z]{3}", currency) or not all(
        type(cap) is int and cap >= 0 for cap in (action_cap_cents, order_cap_cents)
    ):
        raise ValueError("Expected a currency code and nonnegative integer limits in cents")
    return db.execute(
        QUERY,
        dict(
            currency=currency,
            action_cap_cents=action_cap_cents,
            order_cap_cents=order_cap_cents,
            case_id=case_id,
            detail=detail,
        ),
    )


def findings(
    db, *, currency: str, action_cap_cents: int, order_cap_cents: int
) -> dict[str, tuple[str, str]]:
    rows = _query(db, currency, action_cap_cents, order_cap_cents)
    return {r["case_id"]: (r["finding"], r["reason"]) for r in rows}


def _utc(timestamp):
    if timestamp is None:
        return "missing"
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _money(cents, currency):
    if cents is None:
        return "missing"
    prefix = "$" if currency == "USD" else (currency or "?") + " "
    return f"{prefix}{cents // 100:,}.{cents % 100:02}"


def _label(n):
    label = ""
    while n:
        n, digit = divmod(n - 1, 26)
        label = chr(65 + digit) + label
    return label


def sheet(db, case_id, *, currency, action_cap_cents, order_cap_cents) -> str:
    if case_id is None:
        raise KeyError(case_id)
    rows = _query(db, currency, action_cap_cents, order_cap_cents, case_id, detail=True).fetchall()
    if not rows:
        raise KeyError(case_id)
    return _render(rows, currency, action_cap_cents, order_cap_cents)


def _render(rows, currency, action_cap_cents, order_cap_cents):
    d = rows[0]
    rule = "Record conflict" if d["problem"] else "Rule " + d["rule"][0]
    lines = [
        f"Suggested: {d['finding'].upper()}  |  {rule}  |  Cutoff {_utc(d['known_at'])} UTC",
        d["reason"],
        "",
        f"Limits ({currency}): {_money(action_cap_cents, currency)} per refund"
        f"  /  {_money(order_cap_cents, currency)} per order",
    ]
    if d["problem"] or d["rule"] == "1a":
        lines.append("Order total withheld: no reliable calculation through A.")
    else:
        prior = d["earlier_cents"]
        added = d["posted"]
        if added is None:
            lines.append(
                f"Earlier confirmed: {_money(prior, currency)}  |  Total through A unknown"
            )
        else:
            total = prior + added
            lines.append(
                f"Known: {_money(prior, currency)} earlier + {_money(added, currency)} A"
                f" = {_money(total, currency)} through A"
            )
    if d["complete_through"] is None:
        lines.append("History: no completeness attestation by cutoff.")
    else:
        lines.append(
            f"History: complete through {_utc(d['complete_through'])}"
            f"  (seen {_utc(d['attested_at'])})"
        )
    if not d["problem"] and d["rule"] != "1a":
        if d["complete_through"] is None or d["complete_through"] < d["issued"]:
            lines.append(f"  Gap: coverage needed through {_utc(d['issued'])}. Total is a minimum.")
        if d["gap"] and d["gap"] != d["reason"]:
            lines.append(d["gap"])
    lines += [
        "",
        "A = refund under review. Times UTC. Running = confirmed amounts only.",
        "   Issued               Seen                      Amount  Result   Approval  Running",
    ]
    labels = {d["refund_id"]: "A"}

    # Keep one page on long orders. Preserve conflicts, A and gaps before routine
    # history; the SQL running amounts still include all omitted contributions.
    def priority(i):
        r = rows[i]
        routine = r["role"] in ("earlier", "failed") and r["simultaneous"] == 1
        return (r["role"] != "target", not r["conflict"], r["role"] == "replaced", routine, -i)

    shown = sorted(range(len(rows)), key=priority)[:28]
    for i in sorted(shown):
        r = rows[i]
        if r["item"] is None:
            continue
        tag = labels.setdefault(r["item"], _label(len(labels) + 1))
        note = r["role"]
        if d["problem"]:
            note = "conflict" if r["conflict"] else "held"
            if r["other_seen"] is not None:
                note = f"other order: {_utc(r['other_seen'])}"
        elif r["running"] is not None:
            note = _money(r["running"], currency)
            if r["simultaneous"] > 1:
                note += " (tie)"
        elif note == "target":
            note = "unknown"
        lines.append(
            f"{tag:<2} {_utc(r['issued_at']):19}  {_utc(r['seen_at']):19}  "
            f"{_money(r['amount_cents'], r['currency']):>10}  "
            f"{r['outcome'] or 'missing':7}  {r['approval'] or 'missing':8}  {note}"
        )
    if not any(r["is_target"] for r in rows):
        lines.append("A  No matching refund visible by cutoff.")
    if len(shown) < len(rows):
        lines.append(f"{len(rows) - len(shown)} rows omitted for space. Verify the full ledger.")
    if d["duplicates"]:
        lines.append(f"Exact duplicate evidence rows ignored on this order: {d['duplicates']}.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if _in_git(args.out):
        parser.error("Refusing to write sheets inside a Git repository")
    policy = _manifest(args.export)["policy"]
    with closing(open_export(args.export)) as db:
        paths = {
            case: args.out / f"{case}.txt" for (case,) in db.execute("SELECT case_id FROM cases")
        }
        if any(p.exists() or p.is_symlink() for p in paths.values()):
            parser.error("Refusing to overwrite existing sheets")
        args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
        rows = _query(db, **policy, detail=True)
        for case, group in groupby(rows, itemgetter("case_id")):
            text = _render(list(group), **policy)
            fd = os.open(paths[case], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
    return 0


if __name__ == "__main__":
    main()
