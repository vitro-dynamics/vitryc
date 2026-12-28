"""Local synthetic integration checks: python -m engineering.electric.check -v."""

import os
import subprocess
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from vitryc import Vitryc, sdk
from vitryc.journal.archive import VersionConflict
from vitryc.observation.runtime import Observer

from .journal import RuntimeJournal
from .shape import Version, snapshot


@contextmanager
def cluster(port: int = 0) -> Iterator[str]:
    """Private socket and no inherited libpq settings. TCP only for the sandboxed live check."""
    package = find_spec("pgserver")
    if not package or not package.origin:
        raise RuntimeError("Install requirements-check.txt with Python 3.12")
    binaries = Path(package.origin).parent / "pginstall/bin"
    clean = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    with patch.dict(os.environ, clean, clear=True), TemporaryDirectory(dir="/tmp") as tmp:
        data = Path(tmp) / "data"
        subprocess.run(
            [
                binaries / "initdb",
                "-D",
                data,
                "-U",
                "owner",
                "--no-locale",
                "-E",
                "UTF8",
                "--auth-local=trust",
                f"--auth-host={'scram-sha-256' if port else 'reject'}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        ctl = [str(binaries / "pg_ctl"), "-D", str(data), "-w", "-s"]
        listen = (
            f"-c listen_addresses=127.0.0.1 -c port={port}" if port else "-c listen_addresses=''"
        )
        options = f"-k {tmp} {listen} -c wal_level=logical -c shared_buffers=16MB"
        subprocess.run([*ctl, "-l", Path(tmp) / "log", "-o", options, "start"], check=True)
        try:
            yield make_conninfo(host=tmp, port=port or 5432, dbname="postgres", user="owner")
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True)


def install(owner: str) -> None:
    """Apply the schema, publication and split roles to an empty disposable cluster."""
    with psycopg.connect(owner) as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text())
        db.execute(Path(__file__).with_name("reviews.sql").read_text())
        db.execute("""
            CREATE ROLE app_writer LOGIN;
            GRANT USAGE ON SCHEMA vitryc_private TO app_writer;
            GRANT SELECT, INSERT ON vitryc_private.runtime_graph, vitryc_private.reviews TO app_writer;
            CREATE ROLE projection_reader LOGIN REPLICATION;
            GRANT USAGE ON SCHEMA vitryc_sync TO projection_reader;
            GRANT SELECT ON vitryc_sync.runtime_versions, vitryc_sync.review_versions TO projection_reader;
        """)
        db.execute(Path(__file__).with_name("publication.sql").read_text())
        print("Synthetic PostgreSQL:", db.info.server_version)


class JournalChecks(unittest.TestCase):
    owner: str
    writer: str
    reader: str
    store: RuntimeJournal

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner = cls.enterClassContext(cluster())
        cls.writer = make_conninfo(cls.owner, user="app_writer")
        cls.reader = make_conninfo(cls.owner, user="projection_reader")
        cls.store = RuntimeJournal(cls.writer)
        install(cls.owner)

    def test_synthetic_sqlite_backfill(self) -> None:
        project = uuid4()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source"
            sdk.initialize(path)
            source = Vitryc(path)
            obs = Observer("synthetic-backfill")
            pins: list[str] = []

            def record() -> None:
                pins.append(obs.state()["checkpoint"])
                source.save_runtime(obs.export(), expected_version=len(pins) - 1)

            record()
            obs.call("a", "lookup", {"x": 1})
            record()
            obs.neural({"signal": "example"})
            obs.result("a", "lookup", None, ok=False)
            record()
            obs.finish(b"unavailable")
            record()
            for version, pin in enumerate(pins, 1):
                trace = source.load_runtime("synthetic-backfill", version=version, checkpoint=pin)
                saved = self.store.save(
                    project, trace, expected_version=version - 1, checkpoint=pin
                )
                self.assertEqual((saved.created, saved.version), (True, version))
                self.assertEqual(
                    self.store.load(project, saved.run, version, checkpoint=pin), trace
                )

    def test_pinned_history_and_isolation(self) -> None:
        project, other = uuid4(), uuid4()
        obs = Observer("synthetic")
        pin = obs.call("a", "lookup", {"x": 1})["checkpoint"]
        prefix = obs.export()
        first = self.store.save(project, prefix, expected_version=0, checkpoint=pin)
        self.assertTrue(first.created)
        retry = self.store.save(project, prefix, expected_version=1, checkpoint=pin)
        self.assertFalse(retry.created)
        with self.assertRaises(VersionConflict):
            self.store.save(project, prefix, expected_version=0, checkpoint=pin)
        with self.assertRaises(ValueError):
            self.store.load(other, "synthetic", 1, checkpoint=pin)
        second = self.store.save(other, prefix, expected_version=0, checkpoint=pin)
        self.assertNotEqual(first.stream_id, second.stream_id)
        obs.result("a", "lookup", {"found": True})
        final = obs.finish(b"ok")["checkpoint"]
        receipt = self.store.save(project, obs.export(), expected_version=1, checkpoint=final)
        self.assertEqual((receipt.stream_id, receipt.version), (first.stream_id, 2))
        self.assertEqual(self.store.load(project, "synthetic", 1, checkpoint=pin), prefix)
        self.assertEqual(self.store.load(project, "synthetic", 2, checkpoint=final), obs.export())
        with self.assertRaises(ValueError):
            self.store.load(project, "synthetic", 2, checkpoint=pin)
        with self.assertRaises(ValueError):
            self.store.save(project, prefix, expected_version=2, checkpoint=pin)
        with self.assertRaises(ValueError):
            self.store.save(other, obs.export(), expected_version=1, checkpoint=pin)
        fork = Observer("synthetic")
        fork.call("a", "lookup", {"x": 2})
        bad = fork.finish(b"different")["checkpoint"]
        with self.assertRaises(ValueError):
            self.store.save(other, fork.export(), expected_version=1, checkpoint=bad)

    def test_graph_corruption_fails_read_and_append(self) -> None:
        project = uuid4()
        obs = Observer("tamper")
        pin = obs.call("a", "lookup", {})["checkpoint"]
        self.store.save(project, obs.export(), expected_version=0, checkpoint=pin)
        with psycopg.connect(self.owner) as db:
            db.execute(
                """UPDATE vitryc_private.runtime_graph
                          SET document = replace(document, '"at":0', '"at":1')
                          WHERE project_id=%s""",
                (project,),
            )
        with self.assertRaises(ValueError):
            self.store.load(project, "tamper", 1, checkpoint=pin)
        final = obs.finish(b"ok")["checkpoint"]
        with self.assertRaises(ValueError):
            self.store.save(project, obs.export(), expected_version=1, checkpoint=final)

    def test_competing_first_writes(self) -> None:
        project, barrier = uuid4(), Barrier(2)

        def save(value: bytes) -> bool:
            obs = Observer("race")
            pin = obs.finish(value)["checkpoint"]
            barrier.wait(timeout=5)
            try:
                return self.store.save(
                    project, obs.export(), expected_version=0, checkpoint=pin
                ).created
            except VersionConflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(save, (b"one", b"two")), [True, False])

    def test_projection_failure_rolls_back_graph(self) -> None:
        project = uuid4()
        obs = Observer("rollback")
        pin = obs.finish(b"ok")["checkpoint"]
        with psycopg.connect(self.owner, autocommit=True) as db:
            db.execute(
                "ALTER TABLE vitryc_sync.runtime_versions ADD CONSTRAINT fail CHECK(false) NOT VALID"
            )
            try:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    self.store.save(project, obs.export(), expected_version=0, checkpoint=pin)
            finally:
                db.execute("ALTER TABLE vitryc_sync.runtime_versions DROP CONSTRAINT fail")
        with self.assertRaises(ValueError):
            self.store.load(project, "rollback", 1, checkpoint=pin)

    def test_least_privilege(self) -> None:
        for role, query in [
            (self.writer, "DELETE FROM vitryc_private.runtime_graph WHERE false"),
            (self.writer, "UPDATE vitryc_private.runtime_graph SET version = 1 WHERE false"),
            (self.writer, "INSERT INTO vitryc_sync.runtime_versions DEFAULT VALUES"),
            (self.reader, "SELECT * FROM vitryc_private.runtime_graph"),
            (self.reader, "DELETE FROM vitryc_sync.runtime_versions WHERE false"),
            (self.reader, "SELECT * FROM vitryc_private.reviews"),
            (self.writer, "DELETE FROM vitryc_private.reviews WHERE false"),
            (self.writer, "INSERT INTO vitryc_sync.review_versions DEFAULT VALUES"),
        ]:
            with (
                self.assertRaises(psycopg.errors.InsufficientPrivilege),
                psycopg.connect(role) as db,
            ):
                db.execute(query)

    def test_logical_publication_and_shape(self) -> None:
        project = uuid4()
        obs = Observer("private-run-label")
        pin = obs.call("a", "private-tool-label", {})["checkpoint"]
        with psycopg.connect(self.reader, autocommit=True) as db:
            db.execute("SELECT pg_create_logical_replication_slot('demo_slot', 'pgoutput', true)")
            self.store.save(project, obs.export(), expected_version=0, checkpoint=pin)
            final = obs.finish(b"ok")["checkpoint"]
            receipt = self.store.save(project, obs.export(), expected_version=1, checkpoint=final)
            changes = db.execute("""SELECT data FROM pg_logical_slot_get_binary_changes(
                'demo_slot', NULL, NULL, 'proto_version', '1', 'publication_names', 'electric_publication_default')""").fetchall()
        wal = b"".join(row[0] for row in changes)
        self.assertEqual(sum(row[0].startswith(b"I") for row in changes), 2)
        self.assertIn(b"runtime_versions", wal)
        self.assertIn(str(receipt.stream_id).encode(), wal)
        for private in (
            b"runtime_graph",
            b"private-run-label",
            b"private-tool-label",
            pin.encode(),
            final.encode(),
        ):
            self.assertNotIn(private, wal)

        # Real projection rows; only the Electric HTTP server is simulated.
        with psycopg.connect(self.reader) as db:
            rows = db.execute(
                """SELECT project_id, stream_id, version, event_count
                FROM vitryc_sync.runtime_versions WHERE project_id=%s AND stream_id=%s ORDER BY version""",
                (project, receipt.stream_id),
            ).fetchall()
        columns = "project_id,stream_id,version,event_count"

        def page(request: httpx.Request) -> httpx.Response:
            self.assertEqual((request.method, request.url.path), ("GET", "/v1/shape"))
            params = dict(request.url.params)
            first_page = params["offset"] == "-1"
            self.assertEqual(
                params,
                {
                    "table": "vitryc_sync.runtime_versions",
                    "where": "project_id = $1 AND stream_id = $2",
                    "params[1]": str(project),
                    "params[2]": str(receipt.stream_id),
                    "columns": columns,
                    "queryable_columns": columns,
                    **({"offset": "-1"} if first_page else {"handle": "shape-a", "offset": "0_0"}),
                },
            )
            value = dict(
                zip(columns.split(","), map(str, rows[0 if first_page else 1]), strict=True)
            )
            batch: list[object] = [{"headers": {"operation": "insert"}, "value": value}]
            control = "snapshot-end" if first_page else "up-to-date"
            batch.append({"headers": {"control": control}})
            return httpx.Response(
                200, headers={"electric-handle": "shape-a", "electric-offset": "0_0"}, json=batch
            )

        with httpx.Client(
            base_url="https://mock.invalid", transport=httpx.MockTransport(page)
        ) as client:
            self.assertEqual(
                snapshot(client, project, receipt.stream_id), (Version(1, 1), Version(2, 2))
            )

    def test_shape_rejects_incomplete_or_wrong_scope(self) -> None:
        project, stream = uuid4(), uuid4()
        row = {
            "project_id": str(project),
            "stream_id": str(stream),
            "version": "1",
            "event_count": "1",
        }
        done = {"headers": {"control": "up-to-date"}}

        def insert(**changes: str) -> object:
            return {"headers": {"operation": "insert"}, "value": {**row, **changes}}

        for batch in [
            [insert()],
            [insert(), {"headers": {"control": "must-refetch"}}],
            [insert(), {"headers": {"control": "snapshot-end"}}],
            [insert(), {"headers": {"control": "snapshot-end", "operation": "insert"}}, done],
            [insert(), {"headers": {"control": "snapshot-end"}, "value": row}, done],
            [insert(project_id=str(uuid4())), done],
            [insert(stream_id=str(uuid4())), done],
            [insert(document="private"), done],
            [insert(version="2"), done],
            [insert(), insert(), done],
            [insert(), insert(version="2"), done],
        ]:
            with (
                self.subTest(batch=batch),
                httpx.Client(
                    base_url="https://mock.invalid",
                    transport=httpx.MockTransport(
                        lambda _, data=batch: httpx.Response(200, json=data)
                    ),
                ) as client,
                self.assertRaises(ValueError),
            ):
                snapshot(client, project, stream)


if __name__ == "__main__":
    unittest.main()
