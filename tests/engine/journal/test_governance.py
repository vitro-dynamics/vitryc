"""Exercise the operator subcommands against disposable named projects."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import approval, governance, operations, reviews


def crash_approval():
    """Subprocess only: skip Python cleanup and SQLite context unwinding."""
    _, phase, project, draft, digest = sys.argv
    publish = approval._publish

    def interrupt(path, data):
        if phase == "committed" and path.name == "contracts.json":
            os._exit(77)
        publish(path, data)
        if phase == "prepared" or path.name == "contracts.json":
            os._exit(77)

    with workspace.using(sdk.open_project(project)), patch.object(approval, "_publish", interrupt):
        governance._approve(governance._review(draft), digest, "Jo")


class Governance(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "pilot"
        self.gx = Vitryc.init(self.project)
        self.registry = self.project / "contracts.json"
        self.db = self.project / "history.sqlite3"
        self.trace = json.loads((self.project / "trace.json").read_text())
        self.spec = json.loads(self.registry.read_text())["publish-v1"]
        self.draft = self.root / "draft.json"
        self.draft.write_text(json.dumps({"publish-v2": self.spec}))
        self.parser = argparse.ArgumentParser()
        governance.register(self.parser.add_subparsers(dest="action"))

    def command(self, *argv):
        args = self.parser.parse_args(list(map(str, argv)))
        with workspace.using(sdk.open_project(self.project)):
            return governance.run(args)

    def test_governance_through_cli(self):
        def invoke(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", "run.py", "--project", self.project, *args]
                )
            )

        digest = invoke("policy-review", self.draft)["sha256"]
        invoke("policy-approve", self.draft, "--sha256", digest, "--by", "Jo")
        target = self.root / "recent"
        invoke("retain", target, "--max-runs", "1")
        self.assertIn("publish-v2", sdk.open_project(target).contracts)

    def _interrupt(self, phase):
        digest = self.command("policy-review", self.draft)["sha256"]
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from tests.engine.journal.test_governance import crash_approval; crash_approval()",
                phase,
                self.project,
                self.draft,
                digest,
            ]
        )
        self.assertEqual(result.returncode, 77)
        with self.assertRaisesRegex(ValueError, "policy-recover"):
            sdk.open_project(self.project)
        return digest

    def test_recovery_requires_a_pending_working_project(self):
        with self.assertRaisesRegex(ValueError, "--project"):
            governance.recover(None)
        with self.assertRaisesRegex(ValueError, "No pending"):
            governance.recover(self.project)
        (self.project / "manifest.json").touch()
        with self.assertRaisesRegex(ValueError, "working project"):
            governance.recover(self.project)
        self.assertFalse(self.db.exists())

    def test_death_before_sqlite_commit_rolls_back_and_allows_retry(self):
        digest = self._interrupt("prepared")
        self.assertEqual(governance.recover(self.project)["outcome"], "rolled_back")
        self.assertNotIn("publish-v2", sdk.open_project(self.project).contracts)
        self.command("policy-approve", self.draft, "--sha256", digest, "--by", "Jo")

    def test_death_after_commit_blocks_existing_writer_and_cli_finishes_without_draft(self):
        digest = self._interrupt("committed")
        self.draft.unlink()
        self.assertNotIn("publish-v2", json.loads(self.registry.read_text()))
        with self.assertRaisesRegex(ValueError, "policy-recover"):
            self.gx.ingest(self.trace, contract="publish-v1", expected_version=0)
        result = subprocess.check_output(
            [sys.executable, "run.py", "--project", self.project, "policy-recover"]
        )
        self.assertEqual(json.loads(result), {"contract": "publish-v2", "outcome": "installed"})
        self.assertEqual(sdk.open_project(self.project).contracts["publish-v2"], self.spec)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(
                db.execute("SELECT contract,sha256,operator FROM policy_approvals").fetchall(),
                [("publish-v2", digest, "Jo")],
            )

    def test_death_after_rename_requires_agreement_before_clearing_marker(self):
        self._interrupt("installed")
        installed = self.registry.read_bytes()
        self.registry.write_text(json.dumps({"publish-v2": self.spec}))
        with self.assertRaisesRegex(ValueError, "Registry or pending draft changed"):
            governance.recover(self.project)
        self.registry.write_bytes(installed)
        with closing(sqlite3.connect(self.db)) as db:
            with db:
                db.execute("UPDATE policy_approvals SET operator='not Jo'")
            with self.assertRaisesRegex(ValueError, "Inconsistent approval"):
                governance.recover(self.project)
            with db:
                db.execute("UPDATE policy_approvals SET operator='Jo'")
        with self.assertRaisesRegex(ValueError, "policy-recover"):
            sdk.open_project(self.project)
        self.assertEqual(governance.recover(self.project)["outcome"], "installed")
        self.assertEqual(self.registry.read_bytes(), installed)
        self.assertIn("publish-v2", sdk.open_project(self.project).contracts)

    def test_retain_rejects_missing_guard_before_rebuilding_staged_reviews(self):
        self.gx.ingest(self.trace, contract="publish-v1", expected_version=0)
        with workspace.using(sdk.open_project(self.project)):
            reviews.add("release-42", 1, "Jo", "open", "Check approval")
        restore = operations.restore

        def damage_stage(snapshot, stage):
            restore(snapshot, stage)
            with closing(sqlite3.connect(stage / "history.sqlite3")) as db:
                db.execute("DROP TRIGGER reviews_DELETE")

        target = self.root / "recent"
        with patch.object(operations, "restore", side_effect=damage_stage):
            with self.assertRaisesRegex(ValueError, "Missing append-only review guards"):
                self.command("retain", target, "--max-runs", 1)
        self.assertFalse(target.exists())
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(reviews.check(db), 1)

    def test_addition_preserves_replay_and_records_local_attestation(self):
        self.gx.ingest(self.trace, contract="publish-v1", expected_version=0)
        review = self.command("policy-review", self.draft)
        self.assertEqual(review["previous"], "publish-v1")
        self.assertEqual(review["draft"], {"publish-v2": self.spec})
        args = ["policy-approve", self.draft, "--sha256", review["sha256"], "--by", "Jo"]
        approval = self.command(*args)
        with self.assertRaises(ValueError):
            self.command(*args)
        installed = sdk.open_project(self.project).contracts
        self.assertEqual(installed, {"publish-v1": self.spec, "publish-v2": self.spec})
        replay = Vitryc(self.project).replay("release-42", version=1, at=20, known=30)
        self.assertEqual(replay["status"], "violation")
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(
                db.execute("SELECT * FROM policy_approvals").fetchall(),
                [("publish-v2", review["sha256"], "Jo", approval["approved_utc"])],
            )

    def test_review_binds_draft_and_installed_versions(self):
        digest = self.command("policy-review", self.draft)["sha256"]
        args = ["policy-approve", self.draft, "--sha256", digest, "--by", "Jo"]
        self.draft.write_text(json.dumps({"publish-v2": {**self.spec, "description": "Changed"}}))
        with self.assertRaisesRegex(ValueError, "repeat policy-review"):
            self.command(*args)
        self.draft.write_text(json.dumps({"publish-v2": self.spec}))
        self.registry.write_text(json.dumps({"publish-v1": self.spec, "other-v1": self.spec}))
        with self.assertRaisesRegex(ValueError, "repeat policy-review"):
            self.command(*args)
        for key in ("publish-v1", "publish", "publish-v0", "ci-v1"):
            self.draft.write_text(json.dumps({key: self.spec}))
            with self.assertRaises(ValueError):
                self.command("policy-review", self.draft)
        self.assertFalse(self.db.exists())

    def test_retain_filters_notes_but_never_splits_runs_or_mutates_source(self):
        for run in ("old", "a", "b"):
            self.gx.ingest({**self.trace, "run": run}, contract="publish-v1", expected_version=0)
        self.gx.ingest(
            {**self.trace, "events": self.trace["events"][:2]},
            contract="publish-v1",
            expected_version=0,
        )
        self.gx.ingest(self.trace, contract="publish-v1", expected_version=1)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE history SET saved=datetime('now','-1 day') WHERE run IN ('a','b')")
            db.execute("""UPDATE history SET saved='2001-01-01 00:00:00'
                          WHERE run='old' OR (run='release-42' AND version=1)""")
        with workspace.using(sdk.open_project(self.project)):
            for run in ("old", "a", "b", "release-42"):
                reviews.add(run, 1, "Jo", "open", "note:" + run)
            reviews.add("release-42", 2, "Jo", "escalate", "later note")
        original = self.db.read_bytes()
        target = self.root / "recent"
        stats = self.command("retain", target, "--days", 7, "--max-runs", 2)
        self.assertEqual((stats["runs"], stats["versions"], stats["excluded_runs"]), (2, 3, 2))
        self.assertFalse((target / "manifest.json").exists())
        fresh = Vitryc(target)
        self.assertEqual({row["run"] for row in fresh.runs()}, {"release-42", "a"})
        self.assertEqual(
            [fresh.replay("release-42", version=i, at=20, known=30)["status"] for i in (1, 2)],
            ["clear", "violation"],
        )
        with closing(sqlite3.connect(target / "history.sqlite3")) as db:
            self.assertEqual(reviews.check(db), 3)
            self.assertEqual(
                db.execute("SELECT id,run,version,note FROM reviews ORDER BY id").fetchall(),
                [
                    (2, "a", 1, "note:a"),
                    (4, "release-42", 1, "note:release-42"),
                    (5, "release-42", 2, "later note"),
                ],
            )
            for sql in (
                "DELETE FROM reviews",
                "UPDATE reviews SET note='change'",
                "INSERT OR REPLACE INTO reviews SELECT * FROM reviews",
            ):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    db.execute(sql)
        with workspace.using(sdk.open_project(target)):
            reviews.add("release-42", 2, "Jo", "resolved", "verified")
            self.assertEqual(len(reviews.export("release-42", 2)["reviews"]), 2)
        self.assertEqual(self.command("retain", self.root / "week", "--days", 7)["runs"], 3)
        with self.assertRaises(FileExistsError):
            self.command("retain", target, "--days", 7)
        self.assertEqual(original, self.db.read_bytes())

    def test_explicit_scope_and_bounds_even_for_empty_project(self):
        with workspace.using(sdk.open_project()), self.assertRaisesRegex(ValueError, "--project"):
            governance.run(self.parser.parse_args(["policy-review", str(self.draft)]))
        target = self.root / "recent"
        for flags in ([], ["--days", 0], ["--max-runs", -1]):
            with self.assertRaises(ValueError):
                self.command("retain", target, *flags)
        with self.assertRaises(ValueError):
            self.command("retain", self.project / "nested", "--days", 1)
        self.assertEqual(self.command("retain", target, "--max-runs", 2)["runs"], 0)
        self.assertFalse(self.db.exists())
        self.assertEqual(Vitryc(target).contracts(), self.gx.contracts())
