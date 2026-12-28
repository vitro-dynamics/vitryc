"""Offline journal checks and private, non-overwriting project snapshots."""

import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import time

from vitryc.journal import archive, checkpoint, history, reviews
from vitryc.rules import contracts
from vitryc import workspace
from vitryc.adapters import document


def check_journal(*, deep=False):
    """Check schema on a probe; on demand, replay every stored version in one read transaction."""
    with archive._connection() as conn:
        return _inspect(conn, deep=deep)


def _inspect(conn, *, deep):
    if conn is None:
        state = {"journal": "empty", "versions": 0, "runs": 0}
        if deep:
            state["journal_pin"] = checkpoint.digest(None)
        return state
    conn.execute("BEGIN")
    conn.execute("SELECT run, version, saved, document FROM history LIMIT 1").fetchone()
    if not deep:
        return {"journal": "readable"}
    if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("Journal failed SQLite quick_check")
    count = runs = 0
    previous = None
    for run, version, raw in conn.execute(
        "SELECT run,version,document FROM history ORDER BY run,version"
    ):
        doc = archive.decode_record(run, raw)
        if previous is None or previous["run"] != run:
            expected = 1
            runs += 1
        else:
            archive.check_append(previous, doc)
        if version != expected:
            raise ValueError("Nonconsecutive journal versions")
        previous = doc
        expected += 1
        count += 1
    from vitryc.journal import task_events
    from vitryc.authorization import once

    notes = reviews.check(conn)
    try:
        task_count = task_events.check(conn)
        signed_count = once.check(conn)
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Malformed task or signed gate record") from exc
    digest = checkpoint.digest(conn)
    return {
        "journal": "verified",
        "runs": runs,
        "versions": count,
        "reviews": notes,
        "journal_pin": digest,
        **({"tasks": task_count} if task_count else {}),
        **({"consumed": signed_count} if signed_count else {}),
    }


def continuity(previous, *, journal_pin):
    """Verify that a specific earlier cut is included in this project, allowing additions."""
    current = workspace.current.get()
    if current.database is None:
        raise ValueError("Continuity requires a named working project")
    archive.require_current()
    prior = archive.open_project(previous)
    with workspace.using(prior), archive._connection() as old:
        before = _inspect(old, deep=True)
        if before["journal_pin"] != journal_pin:
            raise ValueError("Previous journal pin mismatch")
        with workspace.using(current), archive._connection() as live:
            after = _inspect(live, deep=True)
            checkpoint.require_retained(prior.contracts, old, live)
            archive.require_current()
    return dict(
        added_task_count=after.get("tasks", 0) - before.get("tasks", 0),
        added_consumed_count=after.get("consumed", 0) - before.get("consumed", 0),
        retained=True,
        previous_pin=journal_pin,
        journal_pin=after["journal_pin"],
        added_runs=after["runs"] - before["runs"],
        added_versions=after["versions"] - before["versions"],
        added_reviews=after.get("reviews", 0) - before.get("reviews", 0),
    )


def investigations(offset=0):
    """One page of latest versions. Do not guess a root for legacy graphs."""
    if type(offset) is not int or not 0 <= offset <= 2**63 - 1:
        raise ValueError("Invalid offset")
    with archive._connection() as conn:
        if conn is None:
            return {"items": [], "more": False}
        rows = conn.execute(
            """
            SELECT h.run,h.version,h.saved,h.document FROM history h
            JOIN (SELECT run,max(version) AS version FROM history GROUP BY run) latest
            USING(run,version)
            ORDER BY h.saved DESC,h.run LIMIT 26 OFFSET ?
        """,
            (offset,),
        ).fetchall()
    items = []
    for run, version, saved, raw in rows[:25]:
        entry = dict(run=run, version=version, saved=saved)
        try:
            doc = archive.decode_record(run, raw)
            if doc.get("engine") == "contract-v1":
                events = doc["events"]
                view = history.snapshot(
                    doc,
                    doc["root"],
                    max((e["at"] for e in events), default=0),
                    max((e["seen"] for e in events), default=0),
                )
                entry.update(
                    contract=doc["contract"],
                    status=view["status"],
                    coverage=view["evidence_state"],
                    detail=view["next"] if view["status"] == "unknown" else view["failed"],
                )
            else:
                history.validate(doc)
                entry.update(status="unscoped", detail=["Choose a target in History"])
        except (ValueError, KeyError, TypeError, RecursionError):
            entry.update(status="unavailable", detail=["Check the installed contract and journal"])
        items.append(entry)
    return {"items": items, "more": len(rows) > 25}


def _digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _staged_manifest(folder):
    hashes = {"contracts.json": _digest(folder / ".contracts.pending")}
    database = folder / "history.sqlite3"
    if database.is_file():
        hashes[database.name] = _digest(database)
    return {"format": "argus-backup-v1", "sha256": hashes}


def _verify_stage(folder):
    registry = contracts.load(folder / ".contracts.pending")
    with workspace.using(workspace.Workspace(registry, folder / "history.sqlite3")):
        return check_journal(deep=True)


def _snapshot(source, target, *, max_wait=10):
    """Bound sqlite3_backup's otherwise unlimited busy/locked retry loop."""
    waiting = None

    def progress(status, remaining, total):
        nonlocal waiting
        if status in (5, 6):  # SQLITE_BUSY, SQLITE_LOCKED (also on Python 3.9)
            if waiting is None:
                waiting = time.monotonic()
            if time.monotonic() - waiting >= max_wait:
                raise TimeoutError("Snapshot remained locked; stop writers and retry")
        else:
            waiting = None

    source.backup(target, progress=progress, sleep=0.05)


def backup(destination):
    """Take a consistent database cut; only publish after full validation."""
    archive.require_current()
    with workspace.new_project(destination) as folder:
        (folder / ".contracts.pending").write_text(
            json.dumps(workspace.current.get().contracts, indent=2) + "\n", encoding="utf-8"
        )
        with archive._connection() as source:
            if source is not None:
                target = sqlite3.connect(folder / "history.sqlite3")
                try:
                    _snapshot(source, target)
                    # A portable snapshot must never depend on a live WAL or shared memory.
                    if target.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                        raise ValueError("Could not seal the snapshot as a single SQLite file")
                finally:
                    target.close()
        archive.require_current()
        stats = _verify_stage(folder)
        manifest = folder / "manifest.json"
        manifest.write_text(json.dumps(_staged_manifest(folder), indent=2) + "\n", encoding="utf-8")
        pin = _digest(manifest)
    return {**stats, "directory": str(folder), "manifest_pin": pin}


def restore(source, destination, *, manifest_pin=None, journal_pin=None):
    """Verify the exact bytes staged for restore, not a previous read of the source."""
    source = Path(source)
    if any(source.glob("history.sqlite3-*")):
        raise ValueError("Unexpected SQLite sidecar in backup; use a clean snapshot")
    raw = (source / "manifest.json").read_bytes()
    pin = hashlib.sha256(raw).hexdigest()
    if manifest_pin is not None and pin != manifest_pin:
        raise ValueError("Backup manifest pin mismatch")
    expected = document(raw.decode("utf-8"))
    with workspace.new_project(destination) as folder:
        shutil.copyfile(source / "contracts.json", folder / ".contracts.pending")
        db = source / "history.sqlite3"
        if db.exists():
            shutil.copyfile(db, folder / db.name)
        if expected != _staged_manifest(folder):
            raise ValueError("Backup contents do not match the manifest")
        stats = _verify_stage(folder)
        if journal_pin is not None and stats["journal_pin"] != journal_pin:
            raise ValueError("Restored journal pin mismatch")
    return {
        **stats,
        "directory": str(folder),
        "manifest_pin": pin,
        "pinned": manifest_pin is not None,
        "journal_pinned": journal_pin is not None,
    }


def recover_journal():
    """Let SQLite unwind an interrupted write. Never create, rebuild, or drop evidence."""
    path = workspace.current.get().database
    if path is None:
        raise ValueError("Use --project to select an existing working journal")
    archive.require_writable()
    archive.require_current()
    conn = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)
    try:
        # Read-only connections cannot roll back a hot journal. Request a write-capable
        # handle but issue no application writes, schema changes or manual sidecar cleanup.
        conn.execute("SELECT run FROM history LIMIT 1").fetchone()
    finally:
        conn.close()
    return check_journal(deep=True)


def doctor(*, deep=True, allow_ingest=False, journal_pin=None):
    """No implicit journal creation. Never return evidence, host paths or exception details."""
    checks = {}
    try:
        if deep:
            archive.require_current()
        checks.update(check_journal(deep=deep))
        if journal_pin is not None:
            checks["pin_match"] = checks.get("journal_pin") == journal_pin
            if not checks["pin_match"]:
                checks["journal"] = "error"
    except (ValueError, TypeError, sqlite3.Error, OSError, RecursionError):
        checks["journal"] = "error"
    checks["contracts"] = len(contracts.catalog())
    return {"ready": "error" not in checks.values(), "graphql": "not-installed", **checks}
