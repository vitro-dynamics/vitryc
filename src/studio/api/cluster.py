"""Private, single-operator PostgreSQL and offline physical snapshots for Studio."""

import fcntl
import hashlib
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

_DATA = "studio-pg16"
_BACKUP = "studio-backup-1"


def _binary(name: str) -> Path:
    package = find_spec("pgserver")
    if not package or not package.origin:
        raise RuntimeError("Install the Studio Python 3.12 requirements including pgserver")
    return Path(package.origin).parent / "pginstall/bin" / name


def _environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    return {**env, "LC_ALL": "C"}


def _private(info: os.stat_result) -> None:
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o777 != 0o700
    ):
        raise ValueError("Expected an operator-owned private directory (mode 0700, no symlink)")


@contextmanager
def _locked(root: Path, *, create: bool = False) -> Iterator[int]:
    if create:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        _private(os.fstat(fd))
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Studio directory already in use; stop Studio first") from exc
        yield fd
    finally:
        os.close(fd)


def _empty(root: Path) -> None:
    if any(root.iterdir()):
        raise ValueError("Use a new, empty private directory; nothing will be overwritten")


def _initialize(root: Path) -> None:
    _empty(root)
    with TemporaryDirectory(dir=root) as stage:
        data = Path(stage) / "data"
        subprocess.run(
            [
                _binary("initdb"),
                "-D",
                data,
                "-U",
                "owner",
                "--no-locale",
                "-E",
                "UTF8",
                "--auth-local=trust",
                "--auth-host=reject",
                "--data-checksums",
            ],
            env=_environment(),
            stdout=subprocess.DEVNULL,
            check=True,
        )
        data.rename(root / _DATA)


def _check_data(data: Path) -> None:
    _private(data.lstat())
    if (data / "PG_VERSION").read_text().strip() != "16":
        raise ValueError("Expected a Studio PostgreSQL 16 cluster")


def _serve(data: Path) -> None:
    """Supervise only our own postmaster. EOF also covers an abrupt application exit."""
    import psycopg
    from psycopg.conninfo import make_conninfo

    # A short, fresh path avoids Unix socket length limits even for deep project roots.
    with TemporaryDirectory(dir="/tmp") as socket:
        dsn = make_conninfo(
            host=socket, hostaddr="", port=5432, dbname="postgres", user="owner", options=""
        )
        command: list[str | Path] = [
            _binary("postgres"),
            "-D",
            data,
            "-k",
            socket,
            "-p",
            "5432",
            "--listen_addresses=",
            "--unix_socket_permissions=0700",
            "--wal_level=logical",
            "--shared_buffers=16MB",
            "--log_min_messages=fatal",
            "--log_min_error_statement=panic",
        ]
        server = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while True:
                if server.poll() is not None:
                    raise RuntimeError("PostgreSQL exited during startup")
                try:
                    with psycopg.connect(dsn, connect_timeout=2):
                        break
                except psycopg.OperationalError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("PostgreSQL did not become ready") from None
                    time.sleep(0.05)
            print(dsn, flush=True)
            sys.stdin.buffer.read()
        finally:
            # Fast, clean shutdown, including rollback of abandoned connections. Never
            # signal a PID read from the disk (a stale PID may now belong to someone else).
            server.send_signal(signal.SIGINT)
            status = server.wait()
        if status:
            raise RuntimeError("PostgreSQL exited abnormally")


@contextmanager
def database(root: Path, *, create: bool | None = None) -> Iterator[str]:
    """Create or reopen exclusively. Omit create for standalone create-or-open callers."""
    if "PGSERVICE" in os.environ:
        raise ValueError("Unset PGSERVICE before using managed Studio")
    root = root.absolute()
    with _locked(root, create=create is not False) as lock:
        data = root / _DATA
        if create or (create is None and not data.exists()):
            _initialize(root)
        _check_data(data)
        # Keep the lock in the supervisor too, through the last shutdown checkpoint.
        # Popen.__exit__ only waits briefly on Ctrl-C. Our separate session needs
        # EOF on the control pipe and a full wait before the directory can reopen.
        guard = subprocess.Popen(
            [sys.executable, "-I", __file__, "--supervise", data],
            pass_fds=(lock,),
            env=_environment(),
            start_new_session=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            assert guard.stdin is not None and guard.stdout is not None
            with guard.stdin, guard.stdout:
                dsn = guard.stdout.readline().strip()
                if not dsn:
                    raise RuntimeError("Managed PostgreSQL could not start; see stderr")
                yield dsn
        finally:
            guard.wait()
        if guard.returncode:
            raise RuntimeError("Managed PostgreSQL failed to shut down cleanly")


def _offline(data: Path) -> None:
    _check_data(data)
    if (data / "postmaster.pid").exists():
        raise RuntimeError("PostgreSQL may be running; stop it cleanly first")
    control = subprocess.check_output(
        [_binary("pg_controldata"), data], env=_environment(), text=True
    )
    fields = dict(line.split(":", 1) for line in control.splitlines() if ":" in line)
    if fields.get("Database cluster state", "").strip() != "shut down":
        raise RuntimeError("PostgreSQL was not shut down cleanly; restart and stop it first")


def _digest(data: Path) -> str:
    """Cover file contents, paths and empty directories; no external tablespaces."""
    digest = hashlib.sha256()
    for entry in sorted(data.rglob("*")):
        mode = entry.lstat().st_mode
        digest.update(os.fsencode(entry.relative_to(data)) + b"\0")
        if stat.S_ISDIR(mode):
            digest.update(b"D")
        elif stat.S_ISREG(mode):
            with entry.open("rb") as stream:
                digest.update(b"F" + hashlib.file_digest(stream, "sha256").digest())
        else:
            raise ValueError("Studio snapshots do not support links or special files")
    return digest.hexdigest()


def _copy(data: Path, target: Path, expected: str) -> None:
    shutil.copytree(data, target, symlinks=True)
    if _digest(target) != expected:
        raise ValueError("Studio snapshot checksum mismatch")
    # The control file says 'shut down': flush copied pages before publishing it.
    subprocess.run(
        [_binary("initdb"), "--sync-only", "-D", target],
        env=_environment(),
        stdout=subprocess.DEVNULL,
        check=True,
    )


def _separate(left: Path, right: Path) -> None:
    a, b = left.resolve(), right.resolve()
    if a.is_relative_to(b) or b.is_relative_to(a):
        raise ValueError("Use separate, non-nested directories")


def backup(root: Path, destination: Path) -> None:
    """Copy a stopped cluster to a new private snapshot directory."""
    _separate(root, destination)
    with _locked(root), _locked(destination, create=True):
        _empty(destination)
        data = root / _DATA
        _offline(data)
        checksum = _digest(data)
        with TemporaryDirectory(dir=destination) as stage:
            snapshot = Path(stage) / _BACKUP
            snapshot.mkdir(mode=0o700)
            _copy(data, snapshot / "data", checksum)
            (snapshot / "sha256").write_text(checksum + "\n")
            snapshot.rename(destination / _BACKUP)


def restore(root: Path, source: Path) -> None:
    """Restore a trusted, local Studio snapshot into a new empty private root only."""
    _separate(root, source)
    with _locked(source):
        snapshot = source / _BACKUP
        _private(snapshot.lstat())
        data = snapshot / "data"
        _private(data.lstat())
        checksum = (snapshot / "sha256").read_text().strip()
        if _digest(data) != checksum:
            raise ValueError("Studio snapshot checksum mismatch")
        _offline(data)
        with _locked(root, create=True):
            _empty(root)
            with TemporaryDirectory(dir=root) as stage:
                target = Path(stage) / "data"
                _copy(data, target, checksum)
                target.rename(root / _DATA)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--supervise":
        raise SystemExit("Use src.studio.api.cluster.database(root) to manage PostgreSQL")
    _serve(Path(sys.argv[2]))
