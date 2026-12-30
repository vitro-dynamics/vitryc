"""Integration checks against pgserver's real PostgreSQL, on temporary private roots."""

import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psycopg
from psycopg.conninfo import conninfo_to_dict

from src.studio.api.cluster import backup, database, restore


class ManagedPostgres(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.base / "local private data"
        self.snapshot = self.base / "snapshot"
        self.restored = self.base / "restored"

    def test_explicit_reopen_requires_existing_data(self) -> None:
        with self.assertRaises(FileNotFoundError), database(self.root, create=False):
            self.fail("missing directory")
        self.assertFalse(self.root.exists())
        self.root.mkdir(mode=0o700)
        with self.assertRaises(FileNotFoundError), database(self.root, create=False):
            self.fail("missing cluster")
        self.assertFalse(any(self.root.iterdir()))

    def test_private_persistence_and_recovery(self) -> None:
        # Deliberately invalid settings: the client must use only the private socket.
        ambient = {"PGHOSTADDR": "invalid", "PGOPTIONS": "--bad-option", "PGPORT": "bad"}
        with (
            patch.dict(os.environ, ambient),
            self.assertRaisesRegex(RuntimeError, "app error"),
            database(self.root, create=True) as dsn,
        ):
            socket = Path(str(conninfo_to_dict(dsn)["host"]))
            for directory in (self.root, socket):
                self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            with psycopg.connect(dsn) as db:
                settings = db.execute("""
                    SELECT inet_server_addr(), current_setting('listen_addresses'),
                           current_setting('fsync'), current_setting('synchronous_commit')
                """).fetchone()
                self.assertEqual(settings, (None, "", "on", "on"))
                db.execute("CREATE TABLE notes (body text)")
                db.execute("INSERT INTO notes VALUES ('saved')")
            with self.assertRaisesRegex(RuntimeError, "in use"), database(self.root):
                self.fail("duplicate startup")
            with self.assertRaisesRegex(RuntimeError, "in use"):
                backup(self.root, self.snapshot)
            raise RuntimeError("app error")
        self.assertFalse(socket.exists())
        with self.assertRaisesRegex(ValueError, "empty"), database(self.root, create=True):
            self.fail("create on existing cluster")

        with database(self.root) as dsn, psycopg.connect(dsn) as db:
            self.assertEqual(db.execute("SELECT body FROM notes").fetchall(), [("saved",)])
            db.execute("INSERT INTO notes VALUES ('after restart')")
        backup(self.root, self.snapshot)
        with database(self.root) as dsn, psycopg.connect(dsn) as db:
            db.execute("DELETE FROM notes")

        self.restored.mkdir(mode=0o700)
        restore(self.restored, self.snapshot)
        with database(self.restored) as dsn, psycopg.connect(dsn) as db:
            self.assertEqual(
                db.execute("SELECT body FROM notes ORDER BY body").fetchall(),
                [("after restart",), ("saved",)],
            )
        with self.assertRaisesRegex(ValueError, "empty"):
            restore(self.root, self.snapshot)
        with self.assertRaisesRegex(ValueError, "empty"):
            backup(self.root, self.snapshot)
        with self.assertRaisesRegex(ValueError, "non-nested"):
            restore(self.snapshot / "new", self.snapshot)
        with self.assertRaisesRegex(ValueError, "non-nested"):
            backup(self.root, self.root / "new")

        public = self.base / "public"
        public.mkdir()
        public.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"):
            restore(public, self.snapshot)
        self.assertFalse(any(public.iterdir()))

        next(self.snapshot.rglob("postgresql.conf")).write_text("corrupt")
        other = self.base / "other"
        with self.assertRaisesRegex(ValueError, "checksum"):
            restore(other, self.snapshot)
        self.assertFalse(other.exists(), "Reject a damaged snapshot before creating a target")

    def test_interrupt_waits_for_supervisor_to_release_lock(self) -> None:
        # Keep the real supervisor's lock past Popen.__exit__'s short Ctrl-C grace period.
        from src.studio.api import cluster

        wrapper = self.base / "slow_shutdown.py"
        wrapper.write_text(
            f"import runpy, time\nrunpy.run_path({cluster.__file__!r}, run_name='__main__')\n"
            "time.sleep(0.5)\n"
        )
        with (
            patch.object(cluster, "__file__", str(wrapper)),
            self.assertRaises(KeyboardInterrupt),
            database(self.root),
        ):
            raise KeyboardInterrupt
        backup(self.root, self.snapshot)

    def test_unsafe_paths(self) -> None:
        self.root.mkdir()
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"), database(self.root):
            self.fail("public root")
        self.root.chmod(0o700)
        link = self.base / "link"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError), database(link):
            self.fail("symlink root")
        marker = self.root / "keep"
        marker.write_text("not an empty directory")
        with self.assertRaisesRegex(ValueError, "empty"), database(self.root):
            self.fail("unrelated directory")
        self.assertEqual(marker.read_text(), "not an empty directory")

    def test_application_exit_without_context_cleanup(self) -> None:
        # No finally blocks run. The supervisor notices EOF and stops its own child.
        # It inherits the stderr pipe, so communicate() also waits for its exit.
        app = """
import os, sys
from pathlib import Path
from src.studio.api.cluster import database
with database(Path(sys.argv[1])):
    os._exit(0)
"""
        subprocess.run(
            [sys.executable, "-c", app, self.root], stderr=subprocess.PIPE, check=True, timeout=60
        )
        backup(self.root, self.snapshot)  # requires a clean shutdown checkpoint
        data = next(self.root.rglob("postgresql.conf")).parent
        (data / "postmaster.pid").write_text("stale")
        with self.assertRaisesRegex(RuntimeError, "may be running"):
            backup(self.root, self.base / "second snapshot")
