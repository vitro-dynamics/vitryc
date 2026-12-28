"""Local, append-only review notes, separate from the evidence and its verdict."""

from datetime import datetime, timezone

from vitryc.journal import archive, history
from vitryc.adapters import _id


def _key(run, version):
    _id(run)
    if type(version) is not int or not 1 <= version <= 2**63 - 1:
        raise ValueError("Select a positive integer version")


def _validate(reviewer, disposition, note):
    if disposition not in ("open", "escalate", "resolved"):
        raise ValueError("Use open, escalate or resolved")
    for name, value, limit in (("Reviewer", reviewer, 80), ("Note", note, 2000)):
        if not isinstance(value, str) or not value.strip() or "\0" in value or len(value) > limit:
            raise ValueError(f"{name} must be nonblank text of at most {limit} characters")


def _load(conn, run, version):
    row = conn.execute(
        "SELECT document FROM history WHERE run=? AND version=?", (run, version)
    ).fetchone()
    if not row:
        raise ValueError("Unknown run or version")
    return archive.decode_record(run, row[0])


def _exists(conn):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='reviews'"
    ).fetchone()


def _create(conn):
    conn.execute("""CREATE TABLE reviews(
        id INTEGER PRIMARY KEY, run TEXT NOT NULL, version INTEGER NOT NULL,
        reviewer TEXT NOT NULL, disposition TEXT NOT NULL, note TEXT NOT NULL,
        created TEXT NOT NULL, FOREIGN KEY(run,version) REFERENCES history(run,version))""")
    conn.execute("CREATE INDEX reviews_version ON reviews(run,version,id)")
    # REPLACE can bypass DELETE triggers when recursive triggers are disabled.
    for operation, condition in (
        ("UPDATE", ""),
        ("DELETE", ""),
        ("INSERT", "WHEN EXISTS (SELECT 1 FROM reviews WHERE id=NEW.id)"),
    ):
        conn.execute(f"""CREATE TRIGGER reviews_{operation} BEFORE {operation} ON reviews
            {condition} BEGIN SELECT RAISE(ABORT, 'Reviews are append-only'); END""")


def add(run, version, reviewer, disposition, note):
    """Append to the selected version, even if a newer one exists."""
    _key(run, version)
    _validate(reviewer, disposition, note)
    if not archive.database_path().exists():
        raise ValueError("Unknown run or version")
    with archive._connection(write=True) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
        archive.require_current()
        _load(conn, run, version)
        if not _exists(conn):
            _create(conn)
        created = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO reviews(run,version,reviewer,disposition,note,created) "
            "VALUES(?,?,?,?,?,?)",
            (run, version, reviewer, disposition, note, created),
        )
    return dict(reviewer=reviewer, disposition=disposition, note=note, created=created)


def check(conn):
    """Validate annotations and their references in the caller's read transaction."""
    if conn is None or not _exists(conn):
        return 0
    triggers = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='reviews'"
    )
    if not {"reviews_INSERT", "reviews_UPDATE", "reviews_DELETE"} <= {r[0] for r in triggers}:
        raise ValueError("Missing append-only review guards")
    count = 0
    for run, version, reviewer, disposition, note, created, parent in conn.execute("""
        SELECT r.run,r.version,reviewer,disposition,note,created,h.version
        FROM reviews r LEFT JOIN history h USING(run,version) ORDER BY r.id"""):
        _key(run, version)
        _validate(reviewer, disposition, note)
        if parent is None:
            raise ValueError("Review references a missing run or version")
        if datetime.fromisoformat(created).tzinfo != timezone.utc:
            raise ValueError("Expected a UTC review timestamp")
        count += 1
    return count


def _change(prior, doc, finding):
    archive.check_append(prior, doc)
    # Appends are strictly later. An empty prior has no cutoff: even seen=0
    # may reveal the first new event.
    if not prior["events"]:
        return dict(
            before=history.snapshot(prior, doc["root"], 0, 0)["status"],
            after=finding["status"],
            added=sorted(e["id"] for e in finding["events"]),
            revised=[],
        )
    before = max(e["seen"] for e in prior["events"])
    return history.compare(doc, doc["root"], finding["at"], before, finding["seen"])


def export(run, version):
    """Read the saved graph, its root finding, version delta and notes in one snapshot."""
    _key(run, version)
    with archive._connection() as conn:
        if conn is None:
            raise ValueError("Unknown run or version")
        conn.execute("BEGIN")
        doc = _load(conn, run, version)
        reviews = []
        if _exists(conn):
            rows = conn.execute(
                "SELECT reviewer,disposition,note,created FROM reviews "
                "WHERE run=? AND version=? ORDER BY id",
                (run, version),
            )
            reviews = [dict(reviewer=r, disposition=d, note=n, created=c) for r, d, n, c in rows]
        finding = change = None
        if doc["engine"] == "contract-v1":
            at = max((e["at"] for e in doc["events"]), default=0)
            seen = max((e["seen"] for e in doc["events"]), default=0)
            finding = history.snapshot(doc, doc["root"], at, seen)
            if version > 1:
                change = _change(_load(conn, run, version - 1), doc, finding)
    return dict(run=run, version=version, reviews=reviews, finding=finding, doc=doc, change=change)
