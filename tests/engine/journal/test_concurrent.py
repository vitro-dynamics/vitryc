from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, operations, sdk, workspace


class ConcurrentJournal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "live"
        self.client = Vitryc.init(self.project)
        self.database = self.project / "history.sqlite3"

    def test_readers_see_committed_cut_and_standalone_backup(self):
        trace = json.loads((self.project / "trace.json").read_text())
        with self.client.concurrent_journal():
            with self.assertRaises(ValueError), self.client.concurrent_journal():
                pass
            with closing(sqlite3.connect(self.database)) as reader:
                reader.execute("BEGIN")
                self.assertEqual(reader.execute("SELECT count(*) FROM history").fetchone(), (0,))
                self.client.ingest(trace, contract="publish-v1", expected_version=0)
                self.assertEqual(reader.execute("SELECT count(*) FROM history").fetchone(), (0,))
                with workspace.using(sdk.open_project(self.project)):
                    backup = operations.backup(self.root / "snap")
                self.assertEqual(backup["versions"], 1)
                self.assertFalse(list((self.root / "snap").glob("history.sqlite3-*")))
                operations.restore(
                    self.root / "snap", self.root / "copy", journal_pin=backup["journal_pin"]
                )
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("delete",))
        self.assertEqual(self.client.check_journal(journal_pin=backup["journal_pin"])["runs"], 1)

    def test_abrupt_owner_loss_preserves_committed_history(self):
        program = """
import json,os,sys
from pathlib import Path
from vitryc import Vitryc
p=Path(sys.argv[1])
with Vitryc(p).concurrent_journal() as client:
    client.ingest(json.loads((p/'trace.json').read_text()),contract='publish-v1',expected_version=0)
    os._exit(17)
"""
        child = subprocess.run([sys.executable, "-B", "-c", program, self.project], timeout=20)
        self.assertEqual(child.returncode, 17)
        self.assertGreater((self.project / "history.sqlite3-wal").stat().st_size, 0)
        with self.client.concurrent_journal():
            self.assertEqual(self.client.check_journal()["versions"], 1)
        self.assertEqual(
            self.client.replay("release-42", version=1, at=20, known=30)["status"], "violation"
        )
