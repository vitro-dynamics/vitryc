"""Optional Linux/Electric lab. The desktop tests need no Electric service."""

from __future__ import annotations

import subprocess
import venv
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
import unittest

import httpx
import psycopg
from psycopg import sql

from engineering.electric import sandbox
from engineering.electric.check import cluster
from engineering.electric.live import _DB_PORT, _HTTP_PORT, _electric, _until
from src.studio.api.notify import snapshot as shape
from src.studio.api.store import Store
from tests.studio.test_api import Integration as Integration


class Replication(unittest.TestCase):
    def test_notifications(self) -> None:
        self.assertTrue(sandbox.isolated())
        dsn = self.enterContext(cluster(_DB_PORT))
        store = Store(dsn)
        store.install()
        password = secrets.token_hex(24)
        secret = secrets.token_hex(24)
        with psycopg.connect(dsn) as db:
            db.execute((Path(__file__).resolve().parents[3] / "src/studio/api/publication.sql").read_text())
            db.execute(
                sql.SQL("ALTER ROLE projection_reader PASSWORD {}").format(sql.Literal(password))
            )
        project = store.create("Local", "A")
        token = store.issue(project, "reviewer", "owner")
        other = store.create("Local", "B")
        storage = Path(self.enterContext(TemporaryDirectory(dir="/tmp")))
        self.enterContext(_electric(password, secret, storage))
        sync = self.enterContext(
            httpx.Client(
                base_url=f"http://127.0.0.1:{_HTTP_PORT}",
                params={"secret": secret},
                trust_env=False,
            )
        )
        self.assertEqual(shape(sync, project), 0)
        store.ingest(
            token,
            project,
            title="Confidential run",
            source="agent",
            payload={
                "format": "vitryc-capture-1",
                "source": "agent",
                "run": "private",
                "status": "ok",
                "duration_ms": 1,
                "spans": [
                    {
                        "kind": "step",
                        "name": "first",
                        "status": "ok",
                        "duration_ms": 1,
                        "input_tokens": None,
                        "output_tokens": None,
                    }
                ],
            },
        )
        _until(lambda: shape(sync, project) == 1, "metadata notification")
        self.assertEqual(shape(sync, other), 0)
        from src.studio.api.notify import revision

        self.assertEqual(revision(store, token, project, sync), {"revision": 1})


if __name__ == "__main__":
    if "--live" in sys.argv:
        if not sandbox.isolated():
            raise SystemExit(sandbox.run("engineering.electric.check_studio", ["--live"]))
        # Sandbox dependencies are read-only mounts on PYTHONPATH. The isolated (-I)
        # supervisor needs a real virtual environment to see the same packages.
        if sys.prefix == sys.base_prefix:
            with TemporaryDirectory() as tmp:
                env = Path(tmp)
                venv.EnvBuilder(symlinks=True).create(env)
                (site,) = (env / "lib").glob("python*/site-packages")
                mounts = [s for s in sys.path if s.startswith("/tmp/packages-")]
                (site / "mounted.pth").write_text("\n".join(mounts) + "\n")
                raise SystemExit(
                    subprocess.call(
                        [
                            env / "bin/python",
                            "-B",
                            "-m",
                            "engineering.electric.check_studio",
                            "--live",
                        ]
                    )
                )
        sys.argv.remove("--live")
    unittest.main(verbosity=2)
