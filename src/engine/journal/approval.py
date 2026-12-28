"""Durable intent for installing a reviewed registry addition across SQLite and JSON."""

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from vitryc import adapters
from vitryc.rules import contracts


_PENDING = ".policy-approval.pending"


def require_ready(root):
    try:
        (root / _PENDING).lstat()
    except FileNotFoundError:
        return
    raise ValueError("Pending policy approval; stop writers and run --project DIR policy-recover")


def digest(installed, draft):
    payload = json.dumps([installed, draft], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _sync(root):
    fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(path, data):
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write((json.dumps(data, indent=2) + "\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
        _sync(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def require_working(root):
    if (root / "manifest.json").exists() or any(
        (root / name).is_symlink() for name in ("contracts.json", "history.sqlite3", _PENDING)
    ):
        raise ValueError("Approve only in a working project with its own registry and journal")


def install(conn, root, draft, record):
    # Keep even the first rollback distinguishable from a missing approvals table.
    conn.execute("""CREATE TABLE IF NOT EXISTS policy_approvals(
        contract TEXT PRIMARY KEY, sha256 TEXT NOT NULL, operator TEXT NOT NULL,
        approved_utc TEXT NOT NULL)""")
    conn.execute("BEGIN EXCLUSIVE")
    require_working(root)
    require_ready(root)
    installed = contracts.load(root / "contracts.json")
    if digest(installed, draft) != record["sha256"]:
        raise ValueError("Installed registry changed; repeat policy-review")
    conn.execute(
        "INSERT INTO policy_approvals VALUES(:contract,:sha256,:operator,:approved_utc)", record
    )
    intent = {"approval": record, "draft": draft}
    _publish(root / _PENDING, intent)
    # This commit decides the outcome. Never publish an uncommitted policy, even briefly.
    conn.commit()
    conn.execute("BEGIN EXCLUSIVE")
    _finish(conn, root, expected=intent)


def _finish(conn, root, expected=None):
    marker = root / _PENDING
    intent = adapters.document(marker.read_text(encoding="utf-8"))
    if expected is not None and intent != expected:
        raise ValueError("Pending approval changed during install")
    adapters._fields(intent, "approval", "draft")
    record, draft = intent["approval"], intent["draft"]
    adapters._fields(record, "contract", "sha256", "operator", "approved_utc")
    key = adapters._id(record["contract"])
    adapters._fields(draft, key)
    registry = root / "contracts.json"
    installed = contracts.load(registry)
    before = {k: v for k, v in installed.items() if k != key}
    updated = contracts.project_registry({**before, **draft})
    if digest(before, draft) != record["sha256"] or (
        key in installed and digest(before, {key: installed[key]}) != record["sha256"]
    ):
        raise ValueError("Registry or pending draft changed; restore a verified backup")
    row = conn.execute(
        "SELECT sha256,operator,approved_utc FROM policy_approvals WHERE contract=?", (key,)
    ).fetchone()
    if row is None and key not in installed and expected is None:
        outcome = "rolled_back"
    elif row == (record["sha256"], record["operator"], record["approved_utc"]):
        if key not in installed:
            _publish(registry, updated)
        else:
            _sync(root)  # Previous process may have stopped just after rename.
        outcome = "installed"
    else:
        raise ValueError("Inconsistent approval journal; restore a verified backup")
    marker.unlink()
    _sync(root)
    return {"contract": key, "outcome": outcome}


def recover(directory):
    if directory is None:
        raise ValueError("policy-recover requires --project")
    root = Path(directory).resolve()
    require_working(root)
    if not (root / _PENDING).is_file():
        raise ValueError("No pending policy approval to recover")
    database = root / "history.sqlite3"
    # An ordinary workspace must not open until the marker has been reconciled.
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as conn, conn:
        conn.execute("BEGIN EXCLUSIVE")
        return _finish(conn, root)
