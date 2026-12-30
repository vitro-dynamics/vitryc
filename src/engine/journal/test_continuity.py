"""An extension is allowed; a changed or omitted older record is not."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, VersionConflict, operations, sdk, workspace
from vitryc.journal import reviews


class Continuity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "live"
        self.old = self.folder.parent / "snapshot"
        self.client = Vitryc.init(self.folder)
        self.trace = json.loads((self.folder / "trace.json").read_text())
        self.client.ingest(self.trace, contract="publish-v1", expected_version=0)
        with workspace.using(sdk.open_project(self.folder)):
            reviews.add("release-42", 1, "Operator", "open", "review")
            self.pin = operations.backup(self.old)["journal_pin"]

    def test_ordered_merge_and_removal(self):
        self.client.ingest_batch(
            [(dict(self.trace, run=name), 0) for name in ("a", "z")], contract="publish-v1"
        )
        with workspace.using(sdk.open_project(self.folder)):
            reviews.add("a", 1, "Operator", "open", "new")
        after = self.client.check_continuity(self.old, journal_pin=self.pin)
        self.assertEqual((after["added_versions"], after["added_reviews"]), (2, 1))
        self.assertEqual(after["journal_pin"], self.client.check_journal()["journal_pin"])
        with self.assertRaisesRegex(ValueError, "pin mismatch"):
            self.client.check_continuity(self.old, journal_pin=after["journal_pin"])
        with self.assertRaisesRegex(ValueError, "row changed"):
            Vitryc(self.old).check_continuity(self.folder, journal_pin=after["journal_pin"])
        with closing(sqlite3.connect(self.folder / "history.sqlite3")) as db, db:
            db.execute("DROP TABLE reviews")
        self.assertEqual(self.client.check_journal()["reviews"], 0)
        with self.assertRaisesRegex(ValueError, "row changed"):
            self.client.check_continuity(self.old, journal_pin=self.pin)

    def test_batch_conflict_rolls_back_and_malformed_inputs_do_not_write(self):
        fresh = dict(self.trace, run="fresh")
        with self.assertRaises(VersionConflict):
            self.client.ingest_batch([(fresh, 0), (self.trace, 0)], contract="publish-v1")
        for updates in [
            [],
            [(fresh, 0)] * 65,
            [(fresh, 0), (fresh, 1)],
            [(fresh, True)],
            [(fresh, None)],
        ]:
            with self.assertRaises(ValueError):
                self.client.ingest_batch(updates, contract="publish-v1")
        self.assertEqual(self.client.check_journal(journal_pin=self.pin)["runs"], 1)

    def test_policy_change_and_valid_row_edit(self):
        path = self.folder / "contracts.json"
        original = path.read_text()
        registry = json.loads(original)
        registry["publish-v1"]["description"] = "different"
        path.write_text(json.dumps(registry))
        with self.assertRaisesRegex(ValueError, "policy changed"):
            Vitryc(self.folder).check_continuity(self.old, journal_pin=self.pin)
        path.write_text(original)
        with closing(sqlite3.connect(self.folder / "history.sqlite3")) as db, db:
            db.execute("UPDATE history SET document=replace(document,'build-99','build-98')")
        with self.assertRaisesRegex(ValueError, "row changed"):
            self.client.check_continuity(self.old, journal_pin=self.pin)
