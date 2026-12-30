"""Operational checks use disposable projects, no host credentials or network."""

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vitryc.integrations import actions
from vitryc import Vitryc, sdk, workspace
from vitryc.commands import cli
from vitryc.journal import operations


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.project, self.backup, self.restore = (
            root / name for name in ("live", "backup", "restored")
        )
        self.gx = Vitryc.init(self.project)
        self.trace = json.loads((self.project / "trace.json").read_text())
        scope = workspace.using(sdk.open_project(self.project))
        scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

    def test_snapshot_replays_versions_without_later_changes(self):
        self.gx.ingest(
            {**self.trace, "events": self.trace["events"][:2]},
            contract="publish-v1",
            expected_version=0,
        )
        self.gx.ingest(self.trace, contract="publish-v1", expected_version=1)
        original = self.gx.runs()
        self.assertEqual(operations.backup(self.backup)["versions"], 2)
        self.gx.ingest({**self.trace, "run": "after"}, contract="publish-v1", expected_version=0)
        with self.assertRaises(FileExistsError):
            operations.restore(self.backup, self.project)
        self.assertEqual(operations.restore(self.backup, self.restore)["versions"], 2)
        restored = Vitryc(self.restore)
        self.assertEqual(restored.runs(), original)
        self.assertEqual(
            [restored.replay("release-42", version=i, at=20, known=30)["status"] for i in [1, 2]],
            ["clear", "violation"],
        )
        self.assertEqual(len(self.gx.runs()), 3)
        with self.assertRaises(FileExistsError):
            operations.backup(self.backup)
        (self.backup / "contracts.json").write_text("{}")
        other = self.restore.parent / "other"
        with self.assertRaisesRegex(ValueError, "manifest"):
            operations.restore(self.backup, other)
        self.assertFalse(other.exists())

    def test_private_project_and_explicit_contract_export(self):
        contracts = json.loads((self.project / "contracts.json").read_text())
        contracts["other-v1"] = contracts["publish-v1"]
        (self.project / "contracts.json").write_text(json.dumps(contracts))
        output = io.StringIO()
        args = ["vitryc", "--project", str(self.project), "export-contract", "publish-v1"]
        with patch("sys.argv", args), redirect_stdout(output):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(output.getvalue()), {"publish-v1": contracts["publish-v1"]})
        self.assertFalse((self.project / "history.sqlite3").exists())
        with self.assertRaisesRegex(ValueError, "contracts changed"):
            operations.backup(self.backup)
        with workspace.using(sdk.open_project(self.project)):
            operations.backup(self.backup)
        operations.restore(self.backup, self.restore)
        for directory in (self.project, self.backup, self.restore):
            self.assertEqual((directory / ".gitignore").read_text(), "*\n")

    def test_unreadable_version_is_not_a_pass(self):
        self.gx.ingest(self.trace, contract="publish-v1", expected_version=0)
        db = sqlite3.connect(self.project / "history.sqlite3")
        self.addCleanup(db.close)
        with db:
            db.execute("UPDATE history SET document='{}'")
        self.assertEqual(operations.investigations()["items"][0]["status"], "unavailable")
        self.assertFalse(operations.doctor()["ready"])
        with self.assertRaises(ValueError):
            operations.backup(self.backup)
        self.assertFalse(self.backup.exists())

    def test_claim_exit_codes(self):
        for known, code in [(21, 3), (25, 0), (30, 1)]:
            args = [
                "vitryc",
                "--project",
                str(self.project),
                "claim",
                str(self.project / "trace.json"),
                "--contract",
                "publish-v1",
                "--at",
                "20",
                "--known",
                str(known),
                "--gate",
            ]
            output = io.StringIO()
            with patch("sys.argv", args), redirect_stdout(output):
                self.assertEqual(cli.main(), code)
            self.assertIn("status", json.loads(output.getvalue()))
        with patch("sys.argv", args + ["--contract", "missing"]), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(), 2)
        self.assertFalse((self.project / "history.sqlite3").exists())


class Actions(unittest.TestCase):
    @patch.dict("os.environ", {"GH_TOKEN": "test-only"})
    @patch("vitryc.integrations.actions.HTTPSConnection")
    def test_one_attempt_and_no_raw_response(self, https):
        selection = ("fictional/shop", "a" * 40, 15, 7342, 2)
        source = json.loads(Path("examples/evidence/actions-run.json").read_text())
        response = https.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({**source, "other": "private content"}).encode()
        with patch("vitryc.integrations.actions.time.time", return_value=1767225700):
            trace = actions.collect(*selection)
        self.assertEqual(trace["events"][0]["seen"], 1767225700)
        self.assertEqual(trace["events"][0]["facts"], {"result": "success"})
        self.assertNotIn("private content", json.dumps(trace))
        https.assert_called_once_with("api.github.com", timeout=15)
        self.assertEqual(
            https.return_value.request.call_args.args,
            ("GET", "/repos/fictional/shop/actions/runs/7342/attempts/2"),
        )
        with self.assertRaisesRegex(ValueError, "did not match"):
            actions.collect(*selection[:-1], 3)
        response.status = 302
        with self.assertRaisesRegex(ValueError, "HTTP 302"):
            actions.collect(*selection)
        self.assertEqual(https.return_value.request.call_count, 3)

    @patch.dict("os.environ", {"GH_TOKEN": ""})
    @patch("vitryc.integrations.actions.HTTPSConnection")
    def test_requires_explicit_selection_and_token(self, https):
        with self.assertRaisesRegex(ValueError, "GH_TOKEN"):
            actions.collect("fictional/shop", "a" * 40, 15, 7342, 2)
        with self.assertRaisesRegex(ValueError, "owner/repo"):
            actions.collect("fictional/..", "a" * 40, 15, 7342, 2)
        https.assert_not_called()
