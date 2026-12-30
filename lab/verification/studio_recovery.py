"""Offline SQLite Studio recovery rehearsal. Only ever use disposable synthetic data."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory

from src.studio.api.app import Profile, initialize, recover, snapshot
from src.studio.api.errors import Forbidden
from src.studio.api.local_store import LocalStore
from vitryc.capture import observe
from vitryc.execution import ExecutionStore, trace


class ChangedSnapshot(ValueError):
    """The disposable snapshot no longer matches the in-memory file digests."""


def _digests(folder: Path) -> dict[str, bytes]:
    return {p.name: sha256(p.read_bytes()).digest() for p in folder.iterdir()}


def _backup(source: Path, backup: Path) -> dict[str, bytes]:
    # No writes between the two snapshots: they are separate SQLite databases.
    snapshot(source, backup)
    with (
        closing(sqlite3.connect(source / "traces.sqlite3")) as traces,
        closing(sqlite3.connect(backup / "traces.sqlite3")) as target,
    ):
        traces.backup(target)
    return _digests(backup)


def _restore(backup: Path, target: Path, expected: dict[str, bytes]) -> None:
    if _digests(backup) != expected:
        raise ChangedSnapshot("Snapshot changed")
    for name in ("studio.sqlite3", "traces.sqlite3"):
        # Standalone snapshots: read without creating WAL sidecars in the backup.
        uri = (backup / name).absolute().as_uri() + "?immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite integrity check failed")
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("Broken SQLite reference")
    recover(target, backup)  # Requires a new path and verifies the profile's owner access.
    copyfile(backup / "traces.sqlite3", target / "traces.sqlite3")


def run_drill() -> dict[str, int | str]:
    with TemporaryDirectory() as directory:
        base = Path(directory)
        source, backup, target = base / "source", base / "backup", base / "restored"
        source.mkdir(mode=0o700)
        store = LocalStore(source / "studio.sqlite3")
        owner = initialize(source, store, demo=False)
        project = owner.project
        grant = store.manage(owner.token, project, {"actor": "observer", "role": "viewer"})
        viewer = grant["token"]
        members = store.members(owner.token, project)

        with closing(ExecutionStore(source / "traces.sqlite3")) as traces:
            with (
                trace("recovery", store=traces) as session,
                observe(session.run.id, source="drill") as capture,
                capture.span("sum", kind="tool"),
            ):
                result = session.step("sum", sum, fn_args=([2, 3],), effect="read")
                session.set_decision(result)
        payload = capture.export()
        # Keep another connection open so the last commit is still in the WAL.
        with closing(sqlite3.connect(source / "studio.sqlite3")) as reader:
            reader.execute("PRAGMA journal_mode").fetchone()
            case = store.ingest(
                owner.token, project, title="Sum", source="drill", payload=dict(payload)
            )
            expected = _backup(source, backup)
        _restore(backup, target, expected)

        restored = Profile.load(target)
        store = LocalStore(target / "studio.sqlite3")
        if restored != owner or store.members(restored.token, project) != members:
            raise RuntimeError("Owner or membership mismatch")
        detail = store.detail(viewer, project, case["id"])
        if detail["payload"] != payload or detail["pin"] != case["pin"]:
            raise RuntimeError("Capture mismatch")
        with closing(ExecutionStore(target / "traces.sqlite3")) as traces:
            run = traces.get_run(detail["payload"]["run"])
            if run is None or run != session.run or run.decision != 5 or len(run.spans) != 1:
                raise RuntimeError("Trace mismatch")
            runs = len(traces.list_runs())
        cases = len(store.overview(viewer, project)["items"])
        if cases != 1 or runs != 1:
            raise RuntimeError("Unexpected case or run count")
        try:
            store.manage(viewer, project, {"actor": "unexpected", "role": "writer"})
        except Forbidden:
            if store.members(restored.token, project) != members:
                raise RuntimeError("Denied write changed memberships") from None
        else:
            raise RuntimeError("Viewer could grant access")

        # A structurally valid edit should fail before a second restore is published.
        with closing(sqlite3.connect(backup / "traces.sqlite3")) as db:
            db.execute("PRAGMA user_version = 42")
        rejected = base / "rejected"
        try:
            _restore(backup, rejected, expected)
        except ChangedSnapshot:
            if rejected.exists():
                raise RuntimeError("Changed snapshot published") from None
        else:
            raise RuntimeError("Changed snapshot accepted")
        return {
            "restore": "ok",
            "cases": cases,
            "runs": runs,
            "spans": len(run.spans),
            "viewer_write": "denied",
            "changed_backup": "rejected",
        }


def main() -> int:
    try:
        report = run_drill()
    except Exception as exc:
        # Never include credentials, paths or database contents in a shared report.
        print(json.dumps({"drill": "failed", "error": type(exc).__name__}))
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
