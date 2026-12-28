"""Logical journal checkpoints distinguish a valid historical cut from the expected one."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import operations, reviews


class JournalCheckpoint(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "live"
        self.client = Vitryc.init(self.path)
        self.db = self.path / "history.sqlite3"
        self.scope = sdk.open_project(self.path)
        self.trace = json.loads((self.path / "trace.json").read_text())

    def save(self):
        self.client.ingest(self.trace, contract="publish-v1", expected_version=0)
        return self.client.check_journal()["journal_pin"]

    def test_wrong_cut_is_not_corruption_but_must_not_pass(self):
        old = self.save()
        with workspace.using(self.scope):
            snapshot = self.root / "before-review"
            metadata = operations.backup(snapshot)
            reviews.add("release-42", 1, "Jo", "open", "audit ✓")
            new = self.client.check_journal()["journal_pin"]
            self.assertNotEqual(old, new)
            self.assertFalse(operations.doctor(journal_pin=old)["ready"])
            self.assertTrue(operations.doctor(journal_pin=new)["ready"])
        target = self.root / "restored"
        with self.assertRaisesRegex(ValueError, "journal pin"):
            operations.restore(
                snapshot, target, manifest_pin=metadata["manifest_pin"], journal_pin=new
            )
        self.assertFalse(target.exists())
        operations.restore(snapshot, target, journal_pin=old)
        self.assertEqual(Vitryc(target).check_journal(journal_pin=old)["reviews"], 0)
        with self.assertRaisesRegex(ValueError, "read-only"):
            Vitryc(snapshot).ingest(self.trace, contract="publish-v1", expected_version=1)

    def test_exclusive_lock_exhausts_backup_retry_budget(self):
        self.save()
        with (
            closing(sqlite3.connect(self.db)) as writer,
            closing(sqlite3.connect(self.db, timeout=0)) as reader,
            closing(sqlite3.connect(":memory:")) as target,
        ):
            writer.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(TimeoutError):
                operations._snapshot(reader, target, max_wait=0)
            writer.rollback()
            operations._snapshot(reader, target)
            self.assertEqual(target.execute("SELECT count(*) FROM history").fetchone()[0], 1)

    def test_detects_well_formed_edit_and_missing_database(self):
        pin = self.save()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE history SET document=replace(document,'build-99','build-98')")
        self.assertEqual(self.client.check_journal()["journal"], "verified")
        with self.assertRaisesRegex(ValueError, "pin mismatch"):
            self.client.check_journal(journal_pin=pin)
        self.db.rename(self.root / "removed")
        with workspace.using(self.scope):
            self.assertFalse(operations.doctor(journal_pin=pin)["ready"])
            with self.assertRaises(sqlite3.OperationalError):
                operations.recover_journal()
        self.assertFalse(self.db.exists())

    def test_approval_and_registry_are_in_scope_but_json_indentation_is_not(self):
        pin = self.save()
        registry = self.path / "contracts.json"
        data = json.loads(registry.read_text())
        registry.write_text(json.dumps(data, sort_keys=True))
        self.client.check_journal(journal_pin=pin)
        data["publish-v1"]["description"] = "Operator reviewed a different question"
        registry.write_text(json.dumps(data))
        current = Vitryc(self.path)
        new = current.check_journal()["journal_pin"]
        self.assertNotEqual(pin, new)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE policy_approvals(contract,sha256,operator,approved_utc)")
            db.execute(
                "INSERT INTO policy_approvals VALUES('publish-v1','sample','Jo','2026-01-01')"
            )
        self.assertNotEqual(new, current.check_journal()["journal_pin"])
