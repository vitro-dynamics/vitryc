import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import archive, operations, reviews
from lab.studies import phase5


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        project = self.root / "live"
        self.gx = Vitryc.init(project)
        trace = json.loads((project / "trace.json").read_text())
        self.doc = self.gx.normalize(trace, contract="publish-v1")
        self.run = trace["run"]
        scope = workspace.using(sdk.open_project(project))
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

    def test_notes_are_scoped_and_cannot_override_findings(self):
        first = {**self.doc, "events": self.doc["events"][:-1]}
        archive.save(first)
        archive.save(self.doc)
        original = reviews.export(self.run, 2)
        self.assertEqual(original["reviews"], [])
        self.assertEqual(original["finding"]["status"], "violation")
        self.assertEqual(
            original["change"],
            dict(before="clear", after="violation", added=[], revised=["publish"]),
        )
        with archive._connection() as conn:
            self.assertEqual(reviews.check(conn), 0)
        a = reviews.add(self.run, 2, "Sam", "escalate", "Check artifact")
        b = reviews.add(self.run, 1, "Lee", "open", "Review earlier release")
        c = reviews.add(self.run, 2, "Lee", "resolved", "Rollback confirmed")
        self.assertEqual(reviews.export(self.run, 2), {**original, "reviews": [a, c]})
        previous = reviews.export(self.run, 1)
        self.assertEqual(previous["reviews"], [b])
        self.assertEqual(previous["doc"], first)
        self.assertIsNone(previous["change"])
        self.assertEqual(previous["finding"]["status"], "clear")
        self.assertEqual(len(archive.catalog()), 2)
        with archive._connection() as conn:
            self.assertEqual(reviews.check(conn), 3)

    def test_missing_version_and_bad_fields_do_not_write(self):
        with self.assertRaises(ValueError):
            reviews.add(self.run, 1, "Sam", "open", "No run")
        self.assertFalse(archive.database_path().exists())
        archive.save(self.doc)
        for version in (True, "1", 1.0, 0, 2, 2**63):
            with self.subTest(version=version), self.assertRaises(ValueError):
                reviews.add(self.run, version, "Sam", "open", "Check")
        for fields in (
            (" ", "open", "Check"),
            ("a" * 81, "open", "Check"),
            ("Sam", "clear", "Check"),
            ("Sam", "open", None),
            ("Sam", "open", "\t"),
            ("Sam", "open", "a" * 2001),
        ):
            with self.assertRaises(ValueError):
                reviews.add(self.run, 1, *fields)
        self.assertEqual(reviews.export(self.run, 1)["reviews"], [])

    def test_legacy_notes_survive_backup_without_guessing_a_target(self):
        run = archive.save(phase5.refund())["run"]
        entry = reviews.add(run, 1, "Sam", "open", "Choose a target")
        operations.backup(self.root / "backup")
        operations.restore(self.root / "backup", self.root / "copy")
        with workspace.using(sdk.open_project(self.root / "copy")):
            exported = reviews.export(run, 1)
            self.assertEqual(exported["reviews"], [entry])
            self.assertIsNone(exported["finding"])
            self.assertIsNone(exported["change"])

    def test_sql_guards_and_orphan_detection(self):
        archive.save(self.doc)
        reviews.add(self.run, 1, "Sam", "open", "Check")
        with archive._connection(write=True) as conn:
            for sql in (
                "UPDATE reviews SET note='changed'",
                "DELETE FROM reviews",
                "INSERT OR REPLACE INTO reviews SELECT * FROM reviews",
            ):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    conn.execute(sql)
            conn.execute("DELETE FROM history")
        with archive._connection() as conn, self.assertRaisesRegex(ValueError, "missing"):
            reviews.check(conn)

    def test_zero_tick_after_an_empty_version_is_an_addition(self):
        archive.save({**self.doc, "events": []})
        event = dict(self.doc["events"][1], at=0, seen=0)
        archive.save({**self.doc, "events": [event]})
        self.assertEqual(reviews.export(self.run, 2)["change"]["added"], ["review"])
