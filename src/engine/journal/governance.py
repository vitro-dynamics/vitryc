"""Local operator attestations and non-destructive, whole-run retention."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from vitryc import adapters, workspace
from vitryc.journal import approval, archive, operations, reviews
from vitryc.journal.approval import recover as recover
from vitryc.rules import contracts


def register(sub):
    review = sub.add_parser("policy-review", help="Validate and display one new contract version")
    approve = sub.add_parser("policy-approve", help="Install the exact reviewed contract addition")
    for command in (review, approve):
        command.add_argument("draft", type=Path, help="Single-entry JSON from the contract builder")
    approve.add_argument("--sha256", required=True, help="Digest returned by policy-review")
    approve.add_argument("--by", required=True, help="Self-declared local operator label")
    sub.add_parser("policy-recover", help="Reconcile an interrupted local policy approval")
    retain = sub.add_parser("retain", help="Copy recent whole runs to a new project")
    retain.add_argument("directory", type=Path)
    retain.add_argument("--days", type=int, help="Include runs saved in the last N days")
    retain.add_argument("--max-runs", type=int, help="Keep at most N most recently saved runs")


def _review(path):
    draft = contracts.load(path)
    if len(draft) != 1:
        raise ValueError("Review exactly one contract at a time")
    key = next(iter(draft))
    match = re.fullmatch(r"(.+)-v([1-9][0-9]*)", key)
    if not match:
        raise ValueError("Use a versioned contract ID such as publish-v2")
    family, version = match.groups()
    installed = workspace.current.get().contracts
    previous = 0
    for item in contracts.catalog():
        prior = re.fullmatch(re.escape(family) + r"-v([1-9][0-9]*)", item["id"])
        if prior:
            previous = max(previous, int(prior[1]))
    if int(version) <= previous:
        raise ValueError(f"Choose a newer version than {family}-v{previous}")
    contracts.project_registry({**installed, **draft})
    return {
        "contract": key,
        "previous": f"{family}-v{previous}" if previous else None,
        "draft": draft,
        "sha256": approval.digest(installed, draft),
    }


def _approve(review, digest, by):
    if review["sha256"] != digest:
        raise ValueError("Draft or installed registry changed; repeat policy-review")
    root = workspace.current.get().database.parent
    approval.require_working(root)
    record = {
        "contract": review["contract"],
        "sha256": digest,
        "operator": adapters._id(by),
        "approved_utc": datetime.now(timezone.utc).isoformat(),
    }
    with archive._connection(write=True) as conn:
        approval.install(conn, root, review["draft"], record)
    return record


def _retain(directory, days, max_runs):
    if days is None and max_runs is None:
        raise ValueError("Specify --days and/or --max-runs")
    if days is not None and not 1 <= days <= 365000:
        raise ValueError("Choose --days in 1..365000")
    if max_runs is not None and not 1 <= max_runs <= 2**63 - 1:
        raise ValueError("Choose a positive --max-runs within the SQLite integer range")
    if directory.exists() or directory.is_symlink():
        raise FileExistsError(directory)
    directory = directory.resolve()
    if workspace.current.get().database.parent in directory.parents:
        raise ValueError("Choose a destination outside the source project")
    cutoff = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    since = cutoff.strftime("%Y-%m-%d %H:%M:%S") if cutoff else None
    # Never put the unfiltered snapshot in the requested destination, even on failure.
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temp:
        snapshot, stage = Path(temp) / "snapshot", Path(temp) / "stage"
        source = operations.backup(snapshot)
        operations.restore(snapshot, stage)
        with workspace.using(archive.open_project(stage)):
            if source["journal"] != "empty":
                with archive._connection(write=True) as conn:
                    if conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name IN ('task_events','consumed_checks')"
                    ).fetchone():
                        raise ValueError(
                            "Retention of task or consumed decision journals is unsupported; use a full backup"
                        )
                    if conn.execute(
                        "SELECT 1 FROM history WHERE saved IS NULL OR saved IS NOT datetime(saved) LIMIT 1"
                    ).fetchone():
                        raise ValueError("Expected journal save times in SQLite UTC format")
                    conn.execute(
                        """CREATE TEMP TABLE keep AS SELECT run FROM history GROUP BY run
                           HAVING max(saved) >= ? ORDER BY max(saved) DESC, run LIMIT ?""",
                        (since or "", max_runs or -1),
                    )
                    if reviews._exists(conn):
                        # Rebuild only in the private stage. Never disable append-only guards.
                        conn.execute("BEGIN")
                        reviews.check(conn)
                        conn.execute("""CREATE TEMP TABLE kept_reviews AS
                            SELECT * FROM reviews WHERE run IN (SELECT run FROM keep)""")
                        conn.execute("DROP TABLE reviews")
                        reviews._create(conn)
                        conn.execute("INSERT INTO reviews SELECT * FROM kept_reviews ORDER BY id")
                    conn.execute("DELETE FROM history WHERE run NOT IN (SELECT run FROM keep)")
                    conn.commit()
                    conn.execute("VACUUM")
            stats = operations.check_journal(deep=True)
        with workspace.new_project(directory):
            if (stage / "history.sqlite3").exists():
                (stage / "history.sqlite3").rename(directory / "history.sqlite3")
            (stage / "contracts.json").rename(directory / ".contracts.pending")
    return {
        **stats,
        "directory": str(directory),
        "since_utc": since,
        "max_runs": max_runs,
        "excluded_runs": source["runs"] - stats["runs"],
    }


def run(args):
    if workspace.current.get().database is None:
        raise ValueError(f"{args.action} requires --project")
    if args.action == "retain":
        return _retain(args.directory, args.days, args.max_runs)
    review = _review(args.draft)
    if args.action == "policy-review":
        return review
    if args.action == "policy-approve":
        return _approve(review, args.sha256, args.by)
    raise ValueError("Unknown governance action")
