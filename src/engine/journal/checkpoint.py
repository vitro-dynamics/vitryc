"""Versioned content commitment for a single SQLite read snapshot. Not a signature."""

from hashlib import sha256
import json

from vitryc import workspace


FORMAT = "vitryc-journal-v1"


def _line(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("ascii")


def digest(conn):
    """Commit to the project registry and ordered application records, not page layout."""
    h = sha256(_line([FORMAT, workspace.current.get().contracts, conn is not None]))
    for record in _records(conn):
        h.update(record)
    return h.hexdigest()


def _records(conn):
    if conn is None:
        return
    if not conn.in_transaction:
        raise ValueError("Journal fingerprint requires a stable read transaction")
    for row in conn.execute("SELECT run,version,saved,document FROM history ORDER BY run,version"):
        yield _line(["history", *row])
    tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "reviews" in tables:
        for row in conn.execute(
            "SELECT id,run,version,reviewer,disposition,note,created FROM reviews ORDER BY id"
        ):
            yield _line(["review", *row])
    if "policy_approvals" in tables:
        for row in conn.execute(
            "SELECT contract,sha256,operator,approved_utc FROM policy_approvals ORDER BY contract"
        ):
            yield _line(["approval", *row])

    if "task_events" in tables:
        for row in conn.execute(
            "SELECT task,version,request,recorded,body FROM task_events ORDER BY task,version"
        ):
            yield _line(["task", *row])
    if "consumed_checks" in tables:
        for row in conn.execute(
            "SELECT challenge,run,version,record FROM consumed_checks ORDER BY run,version"
        ):
            yield _line(["consumed", *row])


def require_retained(registry, old, live):
    """Every old row must still occur, in primary-key order; additions may interleave."""
    if old is not None and live is None:
        raise ValueError("Previously present journal is missing")
    current = workspace.current.get().contracts
    for key, value in registry.items():
        if key not in current or _line(current[key]) != _line(value):
            raise ValueError("Previously retained policy changed or disappeared")
    remaining = _records(live)
    for expected in _records(old):
        for actual in remaining:
            if expected == actual:
                break
        else:
            raise ValueError("Previously retained journal row changed or disappeared")
