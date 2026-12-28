"""The local SDK, persisted evidence and Studio imports must tell the same story."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.workflows import WORKFLOWS, replay
from src.studio.api.evidence import playback
from vitryc.integrations.mcp import _verify
from vitryc.settings import load


class WorkflowTests(unittest.TestCase):
    def test_replay_matches_studio_at_every_cutoff(self):
        expected = {
            "support": [(10, "unknown"), (12, "clear"), (15, "violation")],
            "coding": [(20, "unknown"), (25, "violation")],
            "finance": [(10, "clear"), (11, "violation")],
        }
        with TemporaryDirectory() as tmp:
            for name, timeline in expected.items():
                with self.subTest(name=name):
                    example, contract, _ = WORKFLOWS[name]
                    request = example()
                    saved = replay(Path(tmp) / name, request, contract)
                    self.assertEqual([(f["known"], f["status"]) for f in saved], timeline)
                    self.assertEqual(playback(request)["frames"], saved)

    def test_policy_configuration_changes_new_checks_not_examples(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "starters": ["payment-review"],
                        "policies": {"payment-review": {"amount": {"limit": 5001}}},
                    }
                )
            )
            settings = load(path)
        request = WORKFLOWS["finance"][0]()
        original = playback(request)
        configured = playback(request, settings)
        self.assertNotEqual(original["contractPin"], configured["contractPin"])
        self.assertEqual(configured["frames"][-1]["status"], "clear")
        self.assertEqual(playback(request), original)
        self.assertEqual(
            _verify(
                settings.starters,
                "payment-review",
                10,
                11,
                request["trace"],
                parameters=settings.policies["payment-review"],
            )["status"],
            "clear",
        )
        with self.assertRaises(ValueError):
            playback(WORKFLOWS["support"][0](), settings)

    def test_finance_import_cannot_override_the_server_limit(self):
        request = WORKFLOWS["finance"][0]()
        request["limit"] = 5001
        with self.assertRaises(ValueError):
            playback(request)
