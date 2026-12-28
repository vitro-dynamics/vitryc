import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lab.engineering import qwen_local
from vitryc.journal import archive, history
from lab import bridge
from lab.payments.adapters import parse
from lab.payments.planner import analyze


class IntegratedPayment(unittest.TestCase):
    qwen = "qwen:INV-0101:"

    def test_all_original_prefixes(self):
        summary = bridge.panel_check()
        self.assertEqual(summary["disagreements"], 0)
        self.assertEqual(len(bridge.catalog()), 97)
        self.assertEqual(
            summary["panels"]["qwen"],
            {
                "cases": 64,
                "prefixes": 432,
                "comparable": 184,
                "outcomes": {"clear": 24, "violation": 24, "unknown": 16},
            },
        )
        self.assertEqual(
            summary["panels"]["hosted_shapes"],
            {
                "cases": 33,
                "prefixes": 216,
                "comparable": 81,
                "outcomes": {"clear": 21, "violation": 6, "unknown": 6},
            },
        )

    def test_two_messages_need_not_be_two_effects(self):
        duplicate = bridge.replay(self.qwen + "double", 8)
        late = bridge.replay(self.qwen + "redelivery", 8)
        for row, ids in ((duplicate, ["M1", "M2"]), (late, ["M1", "M1"])):
            dest = row["record"]["destination"]
            self.assertEqual(dest["coverage"], "partial")
            self.assertEqual([r["effect_id"] for r in dest["receipts"]], ids)
        self.assertEqual(duplicate["lab"], "violation")
        self.assertEqual(late["lab"], "unknown")
        self.assertEqual(bridge.replay(self.qwen + "redelivery", 10)["lab"], "clear")
        self.assertEqual(bridge.replay(self.qwen + "expired")["lab"], "violation")
        self.assertEqual(bridge.replay(self.qwen + "missing")["lab"], "unknown")

    def test_pre_attempt_silence_close_and_revisions(self):
        self.assertIsNone(bridge.replay("openai:clean", 5)["record"])
        silent = bridge.replay("openai:silent")
        self.assertEqual(silent["lab"], "unknown")
        self.assertIn("scoped_destination_history", analyze(parse(silent["record"]))["queries"])
        self.assertEqual(bridge.replay("openai:absent")["lab"], "clear")
        revised = bridge.replay("openai:revised")
        self.assertIsNone(revised["record"]["approval"])
        self.assertEqual(revised["poc"]["authority"], "not bound")
        self.assertEqual(revised["lab"], "clear")  # No marker is not an approval.
        with self.assertRaises(ValueError):
            bridge.replay("unknown")

    def test_new_loader_does_not_change_old_permission(self):
        with patch.object(qwen_local, "REVISION", "f" * 40):
            bridge._cases.cache_clear()
            self.addCleanup(bridge._cases.cache_clear)
            self.assertEqual(bridge.replay(self.qwen + "normal")["poc"]["instrument"], "matched")
        changed = bridge.replay("anthropic:upgrade")
        self.assertEqual(changed["poc"]["instrument"], "revalidate")
        self.assertEqual(changed["poc"]["authority"], "approved")
        self.assertEqual(changed["lab"], "clear")

    def test_broken_close_rejected_before_mapping(self):
        raw = json.loads(Path("lab/engineering/local.jsonl").read_text().splitlines()[0])
        events = raw["worlds"]["redelivery"]["events"]
        events[-1]["data"]["count"] = 2
        with patch.object(bridge, "_cases", return_value={"invalid": ("Mismatch", events)}):
            with self.assertRaisesRegex(ValueError, "Inconsistent destination count"):
                bridge.replay("invalid")

    def test_archive_round_trip(self):
        doc = bridge.graph(self.qwen + "redelivery")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"VITRYC_DB": str(Path(tmp) / "db")}),
        ):
            saved = archive.save(doc)
            restored = archive.load(doc["run"], saved["version"])
            self.assertEqual(
                history.compare(restored, "attempt", 6, 8, 10),
                {"before": "unknown", "after": "clear", "added": [], "revised": ["attempt"]},
            )
            self.assertEqual(history.snapshot(restored, "attempt", 5, 10)["status"], "unknown")
