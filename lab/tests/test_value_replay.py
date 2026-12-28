"""Evidence fixtures, not estimates of human performance."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.studies import value_history, value_attempts, value_review, value_split
from lab.refund_case import build


class ValueReplay(unittest.TestCase):
    def test_proxy_delta_matches_independent_rule_at_all_cutoffs(self):
        report = value_history.run()
        self.assertEqual(report["combined_five_minutes"]["heads"], 291)
        for repo in report["repositories"].values():
            for counts in repo["minutes"].values():
                self.assertEqual(sum(counts["transitions"].values()), counts["heads"])
                for k in ("argus_early_errors", "argus_final_errors", "argus_delta_errors"):
                    self.assertEqual(counts[k], 0)
                self.assertNotIn("violation->clear", counts["transitions"])

    def test_attempt_binding_and_unchanged_control(self):
        r = value_attempts.run()
        self.assertEqual(r["strict_original"]["excluded"], 5)
        self.assertEqual(r["replication"]["transitions"], {"violation->clear": 1})
        record = {
            "repository": {"full_name": "pydantic/pydantic"},
            "head_sha": "a" * 40,
            "id": 1,
            "workflow_id": 52902,
            "created_at": "2026-01-01T00:00:00Z",
            "status": "completed",
            "conclusion": "success",
        }
        row = {
            "selection": [1, "a" * 40, 2, record["created_at"], None, "success"],
            "attempts": [dict(record, run_attempt=i) for i in (1, 2)],
        }
        self.assertEqual(value_attempts._score(row, 1800000000)["latest_only_errors"], 0)
        row["attempts"][1]["head_sha"] = "b" * 40
        self.assertIn("excluded", value_attempts._score(row, 1800000000))

    def test_expansion_can_negate_shorter_summary(self):
        r = value_review.run()
        self.assertEqual(r["decisions"]["assisted"]["errors"], 0)
        self.assertGreater(r["rendered"]["always_expand"]["bytes"], r["rendered"]["plain"]["bytes"])
        self.assertEqual(r["wrong_clears_if_trusted"], 12)

    def test_recovered_split_records_keep_prior_decisions(self):
        r = value_split.run()
        self.assertEqual((r["synthetic_cases"], r["argus_errors"]), (72, 0))
        with TemporaryDirectory() as d:
            record = build(Path(d) / "example")
        self.assertEqual(
            [v["policy"] for v in record["findings"]], ["unknown", "clear", "violation"]
        )
        self.assertEqual({v["issued"] for v in record["findings"]}, {"success"})
        self.assertEqual(
            record["change"],
            dict(before="clear", after="violation", added=[], revised=["decision"]),
        )
        self.assertEqual(record["notes"], 1)
