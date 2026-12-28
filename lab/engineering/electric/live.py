"""Opt-in check against a real Electric server: python -m engineering.electric.live -v."""

import os
import secrets
import subprocess
import sys
import time
import unittest
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from vitryc.observation.runtime import Observer

from . import sandbox
from .check import cluster, install
from .check_reviews import example_packet, sample_note
from .journal import Receipt, RuntimeJournal
from .reviews import ReviewStream
from .shape import Version, review_versions, snapshot

_DB_PORT, _HTTP_PORT = 55432, 53000
_COLUMNS = "project_id,stream_id,version,event_count"


def _until(condition: Callable[[], bool], what: str, seconds: float = 30) -> float:
    start = time.monotonic()
    while not condition():
        if time.monotonic() - start > seconds:
            raise TimeoutError(f"Timed out waiting for {what}")
        time.sleep(0.02)
    return time.monotonic() - start


@contextmanager
def _electric(password: str, secret: str, storage: Path) -> Iterator[None]:
    """One server process; its log stays in the sandbox unless startup or shutdown fails."""
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": "/tmp",
        "LANG": "en_US.UTF-8",
        "RELEASE_DISTRIBUTION": "none",
        "RELEASE_TMP": str(storage),
        "DATABASE_URL": f"postgresql://projection_reader:{password}@127.0.0.1:{_DB_PORT}/postgres?sslmode=disable",
        "ELECTRIC_SECRET": secret,
        "ELECTRIC_PORT": str(_HTTP_PORT),
        "ELECTRIC_STORAGE_DIR": str(storage),
        "ELECTRIC_MANUAL_TABLE_PUBLISHING": "true",
        "ELECTRIC_USAGE_REPORTING": "false",
    }
    log = storage / "electric.log"
    with log.open("ab") as output:
        process = subprocess.Popen(
            ["/app/bin/entrypoint", "start"], env=environment, stdout=output, stderr=output
        )

    def ready() -> bool:
        if process.poll() is not None:
            raise RuntimeError(f"Electric exited with {process.returncode}")
        try:
            health = httpx.get(f"http://127.0.0.1:{_HTTP_PORT}/v1/health")
        except httpx.TransportError:
            return False
        return health.status_code == 200 and health.json() == {"status": "active"}

    try:
        _until(ready, "Electric", 60)
        yield
        process.terminate()
        process.wait(timeout=20)
    except Exception:
        text = log.read_text(errors="replace")[-6000:]
        print(text.replace(password, "***").replace(secret, "***"), file=sys.stderr)
        raise
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


class LiveChecks(unittest.TestCase):
    owner: str
    password: str
    secret: str
    storage: Path
    store: RuntimeJournal
    client: httpx.Client

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner = cls.enterClassContext(cluster(_DB_PORT))
        cls.storage = Path(cls.enterClassContext(TemporaryDirectory(dir="/tmp")))
        cls.password, cls.secret = secrets.token_hex(24), secrets.token_hex(24)
        cls.store = RuntimeJournal(make_conninfo(cls.owner, user="app_writer"))
        install(cls.owner)
        with psycopg.connect(cls.owner) as db:
            db.execute(
                sql.SQL("ALTER ROLE projection_reader PASSWORD {}").format(
                    sql.Literal(cls.password)
                )
            )
        cls.client = cls.enterClassContext(
            httpx.Client(
                base_url=f"http://127.0.0.1:{_HTTP_PORT}", params={"secret": cls.secret}, timeout=30
            )
        )

    def append(self, project: UUID, obs: Observer, version: int) -> Receipt:
        return self.store.save(
            project, obs.export(), expected_version=version, checkpoint=obs.state()["checkpoint"]
        )

    def shape(self, project: UUID, stream: UUID, **extra: str) -> httpx.Response:
        """The request `shape.snapshot` makes, for assertions on the raw protocol."""
        return self.client.get(
            "/v1/shape",
            params={
                "table": "vitryc_sync.runtime_versions",
                "columns": _COLUMNS,
                "queryable_columns": _COLUMNS,
                "where": "project_id = $1 AND stream_id = $2",
                "params[1]": str(project),
                "params[2]": str(stream),
                "offset": "-1",
                **extra,
            },
        )

    def tail(self, project: UUID, stream: UUID) -> tuple[str, str]:
        """Follow the log to its end; return the handle and offset to resume from."""
        response = self.shape(project, stream)
        for _ in range(20):
            response.raise_for_status()
            handle = response.headers["electric-handle"]
            offset = response.headers["electric-offset"]
            if "electric-up-to-date" in response.headers:
                return handle, offset
            response = self.shape(project, stream, handle=handle, offset=offset)
        raise AssertionError("Electric log did not end")

    def test_live_replication(self) -> None:
        self.assertTrue(sandbox.isolated())
        project, other = uuid4(), uuid4()
        obs = Observer("live-private-label")
        obs.call("a", "private-tool-label", {})
        with _electric(self.password, self.secret, self.storage):
            first = self.append(project, obs, 0)
            stream = first.stream_id
            self.assertEqual(snapshot(self.client, project, stream), (Version(1, 1),))
            handle, offset = self.tail(project, stream)
            self.check_replication_stream()

            # The shape already exists, so version 2 can only arrive through replication.
            obs.result("a", "private-tool-label", {"ok": True})
            self.append(project, obs, 1)
            two = (Version(1, 1), Version(2, 2))
            lag = _until(lambda: snapshot(self.client, project, stream) == two, "version 2")
            print(f"Append visible through shape.snapshot after {lag * 1000:.0f} ms")
            tail = self.shape(project, stream, handle=handle, offset=offset)
            self.assertEqual(tail.headers["electric-handle"], handle)
            change = tail.json()[0]
            self.assertEqual(change["value"]["version"], "2")
            self.assertIn("lsn", change["headers"])

            self.check_isolation(project, stream, other)
            self.check_review_versions(project, other)
            handle, offset = self.tail(project, stream)
            self.check_long_poll(project, stream, obs, handle, offset)
            handle, offset = self.tail(project, stream)

        # Electric is down: the writer still commits and the slot retains the change.
        four = Observer("live-private-label")
        four.call("a", "private-tool-label", {})
        four.result("a", "private-tool-label", {"ok": True})
        four.call("b", "private-tool-label", {})
        four.result("b", "private-tool-label", {"ok": True})
        self.append(project, four, 3)
        with _electric(self.password, self.secret, self.storage):
            expected = tuple(Version(n, n) for n in range(1, 5))
            _until(lambda: snapshot(self.client, project, stream) == expected, "catch-up")
            self.assertEqual(self.tail(project, stream)[0], handle)
            self.check_refetch(project, stream, handle, offset)
        log = (self.storage / "electric.log").read_text(errors="replace")
        for private in (
            "private-label",
            "private-tool-label",
            "private-note",
            "Check the corrected amount.",
            self.password,
            self.secret,
        ):
            self.assertNotIn(private, log)

    def check_review_versions(self, project: UUID, other: UUID) -> None:
        packet = example_packet()
        stream = uuid4()
        store = ReviewStream(self.store.dsn, project, stream, packet, packet.pin)
        self.assertEqual(review_versions(self.client, project, stream), ())
        exported = Path(__file__).with_name("studio-example.json").read_bytes()
        for i, receipt in enumerate((exported, sample_note(packet, "private-note-2")), 1):
            store.append(receipt, submission=uuid4(), expected_version=i - 1)

            def caught_up(n: int = i) -> bool:
                return review_versions(self.client, project, stream) == tuple(range(1, n + 1))

            _until(caught_up, "review append")
        entries = store.read()
        self.assertEqual(entries[0].review["note"], "Check the corrected amount.")
        self.assertEqual(entries[-1].review["note"], "private-note-2")
        self.assertEqual(review_versions(self.client, other, stream), ())
        self.assertEqual(snapshot(self.client, project, stream), ())
        private = self.client.get(
            "/v1/shape", params={"table": "vitryc_private.reviews", "offset": "-1"}
        )
        self.assertEqual(private.status_code, 503)
        self.assertNotIn("private-note", private.text)

    def check_replication_stream(self) -> None:
        with psycopg.connect(self.owner) as db:
            row = db.execute(
                """SELECT s.plugin, s.active, r.state, r.usename FROM pg_replication_slots s
                JOIN pg_stat_replication r ON r.pid = s.active_pid"""
            ).fetchall()
        self.assertEqual(row, [("pgoutput", True, "streaming", "projection_reader")])

    def check_isolation(self, project: UUID, stream: UUID, other: UUID) -> None:
        obs = Observer("live-private-label")
        obs.finish(b"other")
        foreign = self.append(other, obs, 0)
        sibling = Observer("sibling")
        second = self.append(project, sibling, 0)
        for scope, rows in [
            ((other, foreign.stream_id), (Version(1, 1),)),
            ((project, second.stream_id), (Version(1, 0),)),
            ((project, stream), (Version(1, 1), Version(2, 2))),
            ((other, stream), ()),
            ((project, foreign.stream_id), ()),
        ]:
            self.assertEqual(snapshot(self.client, *scope), rows)
        denied = httpx.get(
            f"http://127.0.0.1:{_HTTP_PORT}/v1/shape",
            params={"table": "vitryc_sync.runtime_versions", "offset": "-1"},
        )
        self.assertEqual(denied.status_code, 401)
        private = self.client.get(
            "/v1/shape", params={"table": "vitryc_private.runtime_graph", "offset": "-1"}
        )
        self.assertEqual(private.status_code, 503)  # Not in the manual publication.
        self.assertNotIn("private-tool-label", private.text)

    def check_long_poll(
        self, project: UUID, stream: UUID, obs: Observer, handle: str, offset: str
    ) -> None:
        with ThreadPoolExecutor(max_workers=1) as pool:
            waiting = pool.submit(
                self.shape, project, stream, handle=handle, offset=offset, live="true"
            )
            time.sleep(0.3)
            self.assertFalse(waiting.done())
            obs.call("b", "private-tool-label", {})
            self.append(project, obs, 2)
            changes = waiting.result(timeout=20).json()
        self.assertEqual(changes[0]["value"]["version"], "3")

    def check_refetch(self, project: UUID, stream: UUID, handle: str, offset: str) -> None:
        # Owner tampering violates the insert-only contract: the reader must not hide it.
        with psycopg.connect(self.owner) as db:
            db.execute(
                """UPDATE vitryc_sync.runtime_versions SET event_count = 9
                WHERE project_id = %s AND stream_id = %s AND version = 4""",
                (project, stream),
            )

        def rejected() -> bool:
            try:
                snapshot(self.client, project, stream)
            except ValueError:
                return True
            return False

        _until(rejected, "the rejected update")
        with psycopg.connect(self.owner) as db:
            db.execute("TRUNCATE vitryc_sync.runtime_versions")

        def invalidated() -> bool:
            stale = self.shape(project, stream, handle=handle, offset=offset)
            if stale.status_code != 409:
                return False
            self.assertEqual(stale.json()[0]["headers"]["control"], "must-refetch")
            return True

        _until(invalidated, "the stale handle to be refused")
        self.assertEqual(snapshot(self.client, project, stream), ())
        self.assertNotEqual(self.tail(project, stream)[0], handle)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        if not sandbox.isolated():
            raise SystemExit("Refusing to start Electric with a non-loopback interface")
        unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
    print(f"Electric {sandbox.ELECTRIC_VERSION} in a private network namespace")
    raise SystemExit(sandbox.run("engineering.electric.live", ["--inside", *sys.argv[1:]]))
