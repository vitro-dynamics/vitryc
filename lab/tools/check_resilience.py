"""Exercise local SQLite durability in disposable projects. No production paths or services."""

import argparse
from contextlib import closing, contextmanager
import errno
import json
import multiprocessing as mp
from pathlib import Path
import platform
import signal
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from vitryc import Observer, VersionConflict, Vitryc, sdk, workspace
from vitryc.journal import archive, operations, reviews

CTX = mp.get_context("spawn")
CONTRACT = "publish-v1"


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def rejected(action):
    try:
        action()
    except (ValueError, sqlite3.DatabaseError, OSError):
        return True
    return False


def sample(project, run="anchor", size=0):
    trace = json.loads((project / "trace.json").read_text())
    return dict(trace, run=run, model="fixture" + "x" * size)


def seed(root):
    folder = root / "project"
    client = Vitryc.init(folder)
    client.ingest(sample(folder), contract=CONTRACT, expected_version=0)
    return folder


def dbpath(project):
    return project / "history.sqlite3"


def check_anchor(project, *, original=None):
    client = Vitryc(project)
    require(
        [client.replay("anchor", version=1, at=20, known=k)["status"] for k in (21, 25, 30)]
        == ["unknown", "clear", "violation"],
        "Anchor replay changed",
    )
    with workspace.using(sdk.open_project(project)):
        require(
            archive.load("anchor", 1)
            == client.normalize(sample(original or project), contract=CONTRACT),
            "Anchor bytes changed",
        )
        return operations.check_journal(deep=True)


def receive(channel):
    require(channel.poll(30), "Worker missed deadline")
    return channel.recv()


@contextmanager
def workers(count, target, *args):
    processes = []
    channels = []
    try:
        for i in range(count):
            parent, child = CTX.Pipe()
            proc = CTX.Process(target=target, args=(child, i, *args))
            proc.start()
            child.close()
            processes.append(proc)
            channels.append(parent)
        yield processes, channels
    finally:
        for p in processes:
            if p.is_alive():
                p.kill()
            p.join(5)
        for channel in channels:
            channel.close()


def contender(pipe, index, project, run):
    client = Vitryc(project)
    trace = sample(project, run)
    trace["events"][-1]["facts"]["artifact"] = f"candidate-{index}"
    pipe.send("ready")
    require(receive(pipe) == "go", "No start signal")
    try:
        result = client.ingest(trace, contract=CONTRACT, expected_version=1)
        pipe.send(result["version"])
    except VersionConflict:
        pipe.send("conflict")


def contention(root):
    project = seed(root)
    for n in range(4):
        run = f"race-{n}"
        trace = sample(project, run)
        Vitryc(project).ingest(
            dict(trace, events=trace["events"][:2]), contract=CONTRACT, expected_version=0
        )
        with workers(8, contender, project, run) as (procs, pipes):
            require(all(receive(p) == "ready" for p in pipes), "Workers not ready")
            for p in pipes:
                p.send("go")
            outcomes = [receive(p) for p in pipes]
            for p in procs:
                p.join(10)
                require(p.exitcode == 0, "Contender failed")
        require(outcomes.count(2) == 1 and outcomes.count("conflict") == 7, outcomes)
        with workspace.using(sdk.open_project(project)):
            version, doc = archive.latest(run)
        require(
            version == 2
            and doc["events"][-1]["facts"] == {"artifact": f"candidate-{outcomes.index(2)}"},
            "Lost winner",
        )
        require(
            Vitryc(project).replay(run, version=2, at=20, known=30)["status"] == "violation",
            "Winner replay failed",
        )
    require(check_anchor(project)["versions"] == 9, "Unexpected version count")
    return dict(processes=32, winners=4, conflicts=28)


def writer(pipe, index, project, phase):
    def barrier():
        pipe.send(phase)
        require(receive(pipe) == "commit", "Lost controller")

    append = archive._append

    def insert(conn, *args):
        if phase == "spill":
            conn.execute("PRAGMA cache_size=2")
            conn.execute("PRAGMA cache_spill=ON")
        result = append(conn, *args)
        if phase in ("spill", "snapshot") and result["run"] == "batch-a":
            barrier()
        return result

    with workspace.using(sdk.open_project(project)), patch.object(archive, "_append", insert):
        client = Vitryc(project)
        updates = [
            (
                client.normalize(
                    sample(project, name, 48000 if phase == "spill" else 0), contract=CONTRACT
                ),
                0,
            )
            for name in ("batch-a", "batch-b")
        ]
        archive.save_many(updates)
        if phase == "committed":
            barrier()


def interrupted_restore(pipe, index, snapshot, target):
    def pause(**kwargs):
        pipe.send("checking")
        receive(pipe)

    with patch.object(operations, "check_journal", pause):
        operations.restore(snapshot, target)


def kill(proc):
    proc.kill()
    proc.join(10)
    require(proc.exitcode == -signal.SIGKILL, "Worker did not reach SIGKILL")


def crashes(root):
    project = seed(root)
    db = dbpath(project)
    initial = db.read_bytes()
    for phase in ("spill", "committed"):
        with workers(1, writer, project, phase) as (procs, pipes):
            require(receive(pipes[0]) == phase, "Wrong barrier")
            kill(procs[0])
        if phase == "spill":
            require(
                db.read_bytes() != initial and Path(str(db) + "-journal").stat().st_size > 512,
                "No actual page spill",
            )
            with workspace.using(sdk.open_project(project)):
                blocked = rejected(lambda: operations.check_journal(deep=True))
                require(
                    operations.recover_journal()["versions"] == 1,
                    "Recovery did not validate the original cut",
                )
            require(check_anchor(project)["versions"] == 1, "Uncommitted rows survived")
    require(check_anchor(project)["versions"] == 3, "Lost committed batch")
    client = Vitryc(project)
    for run in ("batch-a", "batch-b"):
        try:
            client.ingest(sample(project, run), contract=CONTRACT, expected_version=0)
        except VersionConflict:
            pass
        else:
            raise AssertionError("Unacknowledged commit duplicated")
        with workspace.using(sdk.open_project(project)):
            require(
                archive.latest(run)
                == (1, client.normalize(sample(project, run), contract=CONTRACT)),
                "Cannot reconcile commit",
            )
    return dict(
        kills=2,
        dirty_pages=True,
        read_only_blocked_before_recovery=blocked,
        stale_retries_rejected=2,
    )


def pressure(root):
    project = seed(root)
    client = Vitryc(project)
    updates = [
        (client.normalize(sample(project, name, size), contract=CONTRACT), 0)
        for name, size in [("fits", 0), ("oversize", 48000)]
    ]
    append = archive._append
    completed = []

    def insert(conn, *args):
        pages = conn.execute("PRAGMA page_count").fetchone()[0]
        conn.execute(f"PRAGMA max_page_count={pages + 1}")
        result = append(conn, *args)
        completed.append(result["run"])
        return result

    with workspace.using(sdk.open_project(project)):
        with patch.object(archive, "_append", insert):
            try:
                archive.save_many(updates)
            except sqlite3.OperationalError as exc:
                require(
                    getattr(exc, "sqlite_errorcode", None) == 13
                    or str(exc) == "database or disk is full",
                    exc,
                )
            else:
                raise AssertionError("Expected SQLITE_FULL")
        require(completed == ["fits"] and check_anchor(project)["versions"] == 1, "Partial batch")
        archive.save_many(updates)
        require(check_anchor(project)["versions"] == 3, "Retry failed")
        original = Path.write_text

        def fail(path, *args, **kwargs):
            if path.name == "manifest.json":
                raise OSError(errno.ENOSPC, "simulated snapshot quota")
            return original(path, *args, **kwargs)

        with patch.object(Path, "write_text", fail):
            try:
                operations.backup(root / "snapshot")
            except OSError as exc:
                require(exc.errno == errno.ENOSPC, exc)
            else:
                raise AssertionError("Expected simulated ENOSPC")
        require(not (root / "snapshot").exists(), "Partial snapshot left behind")
    return dict(sqlite_full=True, committed_partial_rows=0, manifest_enospc_injected=True)


def snapshots(root):
    project = seed(root)
    snapshot = root / "snapshot"
    restored = root / "restored"
    observer = Observer("runtime")
    observer.call("read", "lookup", {"order": "7"})
    observer.result("read", "lookup", {"code": "A"})
    checkpoint = observer.finish(b'{"code":"A"}')["checkpoint"]
    client = Vitryc(project)
    client.save_runtime(observer.export(), expected_version=0)
    with workspace.using(sdk.open_project(project)):
        reviews.add("anchor", 1, "reviewer", "open", "replay")
        with workers(1, writer, project, "snapshot") as (procs, pipes):
            require(receive(pipes[0]) == "snapshot", "Writer not paused")
            pin = operations.backup(snapshot)["manifest_pin"]
            pipes[0].send("commit")
            procs[0].join(10)
            require(procs[0].exitcode == 0, "Writer failed")
    require(check_anchor(project)["versions"] == 4, "Source count")
    require(
        operations.restore(snapshot, restored, manifest_pin=pin)["pinned"], "Missing backup pin"
    )
    with workspace.using(sdk.open_project(project)):
        newer = operations.backup(root / "newer")
    require(newer["manifest_pin"] != pin, "Different snapshots had identical pins")
    require(
        rejected(lambda: operations.restore(root / "newer", root / "wrong", manifest_pin=pin)),
        "Accepted another valid snapshot",
    )
    require(not (root / "wrong").exists(), "Created a project for the wrong snapshot")
    stats = check_anchor(restored, original=project)
    require((stats["versions"], stats["reviews"]) == (2, 1), "Inconsistent snapshot")
    require(
        Vitryc(restored).load_runtime("runtime", version=1, checkpoint=checkpoint)
        == observer.export(),
        "Lost checkpoint",
    )
    require(rejected(lambda: operations.restore(snapshot, restored)), "Overwrote a destination")
    damaged = root / "interrupted"
    with workers(1, interrupted_restore, snapshot, damaged) as (procs, pipes):
        require(receive(pipes[0]) == "checking", "Restore not paused")
        kill(procs[0])
    visible = not rejected(lambda: Vitryc(damaged))
    (snapshot / "contracts.json").write_text("{}")
    require(rejected(lambda: operations.restore(snapshot, root / "bad")), "Accepted damaged backup")
    require(not visible, "Killed restore was openable before verification")
    return dict(
        committed_source_versions=4,
        snapshot_versions=2,
        reviews=1,
        pinned_runtime=True,
        rejected_different_snapshot=True,
        interrupted_restore_hidden=True,
    )


def consistency(root):
    project = seed(root)
    db = dbpath(project)
    client = Vitryc(project)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE history SET run='different'")
    with workspace.using(sdk.open_project(project)):
        checks = {
            "load": rejected(lambda: archive.load("different", 1)),
            "latest": rejected(lambda: archive.latest("different")),
            "replay": rejected(lambda: client.replay("different", version=1, at=20, known=25)),
            "append": rejected(
                lambda: client.ingest(
                    sample(project, "different"), contract=CONTRACT, expected_version=1
                )
            ),
            "deep_check": rejected(lambda: operations.check_journal(deep=True)),
        }
    other = root / "empty"
    Vitryc.init(other)
    dbpath(other).touch()
    with workspace.using(sdk.open_project(other)):
        checks["zero_length"] = rejected(lambda: operations.check_journal(deep=True))
    stale = root / "stale"
    old = Vitryc.init(stale)
    with workspace.using(sdk.open_project(stale)):
        path = stale / "contracts.json"
        path.write_text(path.read_text().replace("build-42", "build-99"))
        checks["stale_backup"] = rejected(lambda: operations.backup(root / "outdated"))
        checks["stale_append"] = rejected(
            lambda: old.ingest(sample(stale), contract=CONTRACT, expected_version=0)
        )
    require(
        all(checks.values()), "Not rejected: " + ", ".join(k for k, v in checks.items() if not v)
    )
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scratch",
        type=Path,
        default=Path.cwd(),
        help="Parent for new, disposable test directories",
    )
    args = parser.parse_args()
    if not hasattr(signal, "SIGKILL"):
        parser.error("Requires POSIX SIGKILL")
    results = {
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "os": sys.platform,
    }
    errors = []
    for suite in (contention, crashes, pressure, snapshots, consistency):
        with TemporaryDirectory(dir=args.scratch.resolve(), prefix=".vitryc-87-") as tmp:
            try:
                results[suite.__name__] = suite(Path(tmp))
            except Exception as exc:
                results[suite.__name__] = {"error": f"{type(exc).__name__}: {exc}"}
                errors.append(suite.__name__)
    print(json.dumps(results, indent=2, sort_keys=True))
    if errors:
        raise SystemExit("Failed: " + ", ".join(errors))


if __name__ == "__main__":
    main()
