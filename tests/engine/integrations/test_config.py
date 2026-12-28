"""Exercise actual CLI exits and settings boundaries with no external accounts."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from vitryc.commands.cli import main
from vitryc.settings import load


class IntegrationSettings(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "vitryc.json"
        self.config.write_text("{}")

    def cli(self, *args, expected=0):
        stdout, stderr = StringIO(), StringIO()
        argv = ["vitryc", *args, "--config", str(self.config)]
        with patch("sys.argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(main(), expected, stderr.getvalue())
        if expected == 2:
            self.assertEqual(stdout.getvalue(), "")
            return None
        return json.loads(stdout.getvalue())

    def test_config_is_explicit_and_rejects_typos_credentials_and_paths(self):
        self.config.write_text('{"studio":{"port":8675}}')
        with patch.dict(os.environ, {"VITRYC_CONFIG": str(self.config)}):
            self.assertEqual(load().studio.port, 8675)
            second = self.config.with_name("second.json")
            second.write_text('{"studio":{"port":1234}}')
            self.assertEqual(load(second).studio.port, 1234)
        for bad in (
            '{"studio":{"poll_ms":false}}',
            '{"studio":{"prot":1}}',
            '{"github":{"token":"never"}}',
            '{"studio":{"notes_per_case":251}}',
            '{"starters":["/tmp/demo.json"]}',
            '{"starters":[]}',
            '{"studio":{},"studio":{}}',
            '{"json":{"mapping":{}}}',
            '{"policies":{"publish":{"artifact-v1":{"approved":true}}}}',
            '{"policies":{"payment-review":{"amount":{"other":2}}}}',
        ):
            with self.subTest(bad=bad):
                self.config.write_text(bad)
                self.cli("config", expected=2)

    def test_json_cutoffs_mapping_and_trusted_policy(self):
        command = ("check-json", "examples/evidence/events.json")
        self.assertEqual(self.cli(*command)["status"], "clear")
        self.assertEqual(self.cli(*command, "--known", "21", expected=3)["status"], "unknown")
        self.config.write_text('{"policies":{"publish":{"artifact-v1":{"approved":"build-7"}}}}')
        self.assertEqual(self.cli(*command, expected=1)["status"], "violation")
        body = self.cli(*command, "--studio")
        self.assertEqual(set(body), {"trace", "at", "known", "starter"})
        self.assertEqual(body["trace"]["events"][1]["requires"], ["review"])
        with patch("sys.stdin", StringIO(json.dumps(body["trace"]))):
            self.assertEqual(
                self.cli("check-json", "-", "--native", expected=1)["status"], "violation"
            )
        self.config.write_text('{"starters":["cold-chain"]}')
        self.cli(*command, expected=2)

    def test_live_selection_uses_observation_time_and_is_explicit(self):
        from vitryc import GitHubRun

        data = json.loads(Path("examples/evidence/actions-run.json").read_bytes())
        trace = GitHubRun("fictional/shop", "a" * 40, 15, 7342, 2, 1767225800).normalize(data)
        with patch("vitryc.integrations.actions.collect", return_value=trace) as collect:
            self.cli("check-actions", "--fetch", "-", expected=2)
            self.cli("check-actions", "--public", expected=2)
            collect.assert_not_called()
            self.assertEqual(self.cli("check-actions", "--fetch", "--public")["status"], "clear")
            collect.assert_called_once_with(
                repository="fictional/shop",
                head="a" * 40,
                workflow=15,
                run_id=7342,
                attempt=2,
                public=True,
            )

    def test_actions_selection_is_not_inferred_from_export(self):
        file = "examples/evidence/actions-run.json"
        self.assertEqual(self.cli("check-actions", file)["status"], "clear")
        self.assertEqual(
            self.cli("check-actions", file, "--attempt", "1", expected=3)["status"], "unknown"
        )
        failed = dict(json.loads(Path(file).read_bytes()), conclusion="failure")
        with patch("sys.stdin", StringIO(json.dumps(failed))):
            self.assertEqual(self.cli("check-actions", "-", expected=1)["status"], "violation")
