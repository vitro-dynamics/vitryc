"""Check developer-facing gate behavior, including a policy edited under an existing ID."""

import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from vitryc import Vitryc


class Gate(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "project"
        self.client = Vitryc.init(self.folder)
        self.data = json.loads((self.folder / "trace.json").read_text())
        self.pin = self.client.contract_pin("publish-v1")
        self.expected = dict(contract="publish-v1", pin=self.pin, run="release-42", at=20, known=25)

    def test_pin_binds_installed_rules_and_optional_exact_evidence(self):
        receipt = self.client.gate(self.data, **self.expected)
        self.assertTrue(receipt["passed"])
        self.assertNotIn("events", receipt)
        self.assertNotIn("build-42", json.dumps(receipt))
        pinned = dict(self.expected, trace_pin=receipt["trace_pin"])
        self.assertTrue(self.client.gate(self.data, **pinned)["trace_pinned"])
        with self.assertRaises(ValueError):
            self.client.gate(dict(self.data, run="different"), **pinned)
        with self.assertRaises(ValueError):
            self.client.gate(dict(self.data, model="changed"), **pinned)
        path = self.folder / "contracts.json"
        path.write_text(path.read_text().replace("build-42", "build-99"))
        with self.assertRaisesRegex(ValueError, "Contract pin mismatch"):
            Vitryc(self.folder).gate(self.data, **self.expected)
        self.assertFalse((self.folder / "history.sqlite3").exists())

    def test_cli_only_passes_clear_and_reports_errors_separately(self):
        def check(known, body):
            return run(
                [
                    sys.executable,
                    "-B",
                    "run.py",
                    "--project",
                    self.folder,
                    "gate",
                    "-",
                    "--pin",
                    self.pin,
                    "--run",
                    "release-42",
                    "--contract",
                    "publish-v1",
                    "--at",
                    "20",
                    "--known",
                    str(known),
                ],
                cwd=Path(__file__).resolve().parents[3],
                input=body,
                capture_output=True,
            )

        for known, code, status in [(21, 3, "unknown"), (25, 0, "clear"), (30, 1, "violation")]:
            result = check(known, json.dumps(self.data).encode())
            self.assertEqual(result.returncode, code, result.stderr)
            output = json.loads(result.stdout)
            self.assertEqual(output["status"], status)
            self.assertEqual(output["passed"], code == 0)
        for body in [b'{"run":"x","run":"y"}', b" " * 1_048_577, b"\xff"]:
            result = check(25, body)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
