"""Local, opt-in SQLite journal. Append complete bundles; no overwrite or remote calls."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
from typing import Optional

from vitryc.adapters import document
from vitryc.journal.history import validate
from vitryc.journal import admission, approval
from vitryc.rules import contracts
from vitryc import types as t, workspace


class VersionConflict(ValueError):
    """The caller read a different version of the run."""


def open_project(directory: Optional[t.PathInput] = None) -> workspace.Workspace:
    if directory is None:
        return workspace.Workspace({}, None)
    root = Path(directory).resolve()
    registry = contracts.load(root / "contracts.json")
    approval.require_ready(root)
    return workspace.Workspace(registry, root / "history.sqlite3")


def database_path():
    scope = workspace.current.get()
    if not scope.journal_enabled:
        raise ValueError("A starter has no journal. Use Vitryc.init for persistence.")
    return scope.database or Path(
        os.environ.get("VITRYC_DB", os.environ.get("ARGUS_DB", "scratch/history.sqlite3"))
    )


def require_current():
    """Recheck pinned definitions inside the transaction that uses them."""
    current = workspace.current.get()
    if current.database is not None:
        path = current.database.with_name("contracts.json")
        registry = contracts.load(path)
        approval.require_ready(path.parent)
        if registry != current.contracts:
            raise ValueError("Project contracts changed; reopen the project and review your pins")


def require_writable():
    path = workspace.current.get().database
    if path is not None and path.with_name("manifest.json").exists():
        raise ValueError("Snapshots are read-only; restore into a new project first")


@contextmanager
def _connection(*, write=False):
    path = database_path()
    if not write:
        try:
            path.stat()
        except FileNotFoundError:
            if path.is_symlink():
                raise
            yield None
            return
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            yield conn
        finally:
            conn.close()
        return
    require_writable()
    require_current()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA synchronous=FULL")
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS history(
                run TEXT NOT NULL, version INTEGER NOT NULL, saved TEXT DEFAULT CURRENT_TIMESTAMP,
                document TEXT NOT NULL, PRIMARY KEY(run,version))""")
            yield conn
    finally:
        conn.close()


@contextmanager
def concurrent():
    """Own a local WAL session. Start before workers; join them before closing."""
    path = workspace.current.get().database
    if path is None:
        raise ValueError("Use a named project on a local filesystem")
    require_writable()
    require_current()
    with _connection(write=True) as owner:
        if owner.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise ValueError("Cannot enable SQLite WAL")
        # Changing the mode alone does not attach this connection to shared memory.
        # Take and release a real read snapshot so short-lived writers do not each
        # become the last WAL connection and checkpoint on every close.
        owner.execute("SELECT version FROM history LIMIT 1").fetchall()
        with admission.concurrent_reads(path):
            try:
                yield
            finally:
                # Never truncate sidecars manually. A busy shutdown must be reported.
                if owner.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                    raise ValueError("Busy WAL; stop workers and reopen the session to checkpoint")
                if owner.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                    raise ValueError("Failed to return to rollback journaling")


def catalog():
    with _connection() as conn:
        if conn is None:
            return []
        rows = conn.execute(
            "SELECT run,version,saved FROM history ORDER BY saved DESC,version DESC"
        )
        return [{"run": r, "version": v, "saved_utc": s} for r, v, s in rows]


def decode_record(run, raw):
    """Validate stored data against both its graph schema and the selected SQLite key."""
    doc = validate_record(document(raw))
    if doc["run"] != run:
        raise ValueError("Journal key does not match the document")
    return doc


def latest(run):
    """One consistent version and document for compare-and-append collectors."""
    with admission.read_turn(database_path()), _connection() as conn:
        if conn is None:
            return 0, None
        row = conn.execute(
            "SELECT version, document FROM history WHERE run=? ORDER BY version DESC LIMIT 1",
            (run,),
        ).fetchone()
    if not row:
        return 0, None
    return row[0], decode_record(run, row[1])


def load(run, version):
    with admission.read_turn(database_path()), _connection() as conn:
        if conn is None:
            raise ValueError("Unknown run or version")
        row = conn.execute(
            "SELECT document FROM history WHERE run=? AND version=?", (run, version)
        ).fetchone()
    if not row:
        raise ValueError("Unknown run or version")
    return decode_record(run, row[0])


def check_append(prior, doc):
    events = prior["events"]
    added = doc["events"][len(events) :]
    if (
        not added
        or {**doc, "events": doc["events"][: len(events)]} != prior
        or min(r["seen"] for r in added) <= max((r["seen"] for r in events), default=-1)
    ):
        raise ValueError(
            "Keep the original bundle and append only later observations, or choose a new run ID"
        )


def save(doc, *, expected_version=None):
    return save_many([(doc, expected_version)])[0]


def validate_record(doc):
    """Runtime graphs must round-trip even when imported through generic save."""
    from vitryc.observation import runtime, runtime_journal

    validate(doc)
    if doc["engine"] == "dag-v1" and doc["model"] == runtime.FORMAT:
        runtime_journal.recover(doc)
    return doc


def save_many(updates):
    """Validate every graph, then append them in one version-checked transaction."""
    prepared = []
    for doc, expected_version in updates:
        if expected_version is not None and (
            type(expected_version) is not int or expected_version < 0
        ):
            raise ValueError("Expected version must be a nonnegative integer")
        validate_record(doc)
        data = json.dumps(doc, sort_keys=True, separators=(",", ":"))
        if len(data) > 65536:
            raise ValueError("Archive bundles are limited to 64 KiB of compact JSON")
        prepared.append((doc, data, expected_version))
    if not prepared:
        return []
    with admission.turn(database_path()), _connection(write=True) as conn:
        conn.execute("BEGIN IMMEDIATE")
        require_current()
        return [_append(conn, *item) for item in prepared]


def _append(conn, doc, data, expected_version):
    row = conn.execute(
        "SELECT version,document FROM history WHERE run=? ORDER BY version DESC LIMIT 1",
        (doc["run"],),
    ).fetchone()
    current = row[0] if row else 0
    if expected_version is not None and expected_version != current:
        raise VersionConflict(f"Expected version {expected_version}, found {current}")
    version = 1
    if row:
        previous = decode_record(doc["run"], row[1])
        if row[1] == data:
            return {"run": doc["run"], "version": row[0], "created": False}
        check_append(previous, doc)
        version = row[0] + 1
    conn.execute(
        "INSERT INTO history(run,version,document) VALUES(?,?,?)", (doc["run"], version, data)
    )
    return {"run": doc["run"], "version": version, "created": True}
