"""Verify Vitryc's CI dogfood recorder, idempotent PR comment rendering, and API recall."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples import ci_dogfood


class CiDogfoodTests(unittest.TestCase):
    def test_run_render_history_and_api_recall_round_trip(self) -> None:
        first = ci_dogfood.run_checks(
            repository="vitro-dynamics/vitryc",
            commit="1111111111111111111111111111111111111111",
            pr_number=12,
            workflow_run_id="5001",
        )
        self.assertTrue(first["all_passed"])
        self.assertEqual(first["checks"]["fork_guard"]["guarded_live_writes"], 0)
        self.assertEqual(first["checks"]["differential"]["original_support"], "contradicted")
        self.assertEqual(first["checks"]["differential"]["edited_support"], "supported")
        self.assertTrue(first["checks"]["differential"]["receipt_verified"])
        self.assertEqual(first["checks"]["localization"]["status"], "lead")

        body_one = ci_dogfood.render_comment(first)
        self.assertIn(ci_dogfood.COMMENT_MARKER, body_one)
        self.assertIn("Policy Tested (`publish-v1`)", body_one)
        self.assertIn("Write Lock", body_one)
        self.assertIn("Next Steps:", body_one)
        self.assertIn("Patched with fix", body_one)

        second = ci_dogfood.run_checks(
            repository="vitro-dynamics/vitryc",
            commit="2222222222222222222222222222222222222222",
            pr_number=12,
            workflow_run_id="5002",
        )
        body_two = ci_dogfood.render_comment(second, existing_body=body_one)

        # Simulate GitHub API `GET /repos/{owner}/{repo}/issues/{pr}/comments`
        api_comments = [
            {"id": 101, "updated_at": "2026-12-30T05:00:00Z", "body": "Unrelated review comment"},
            {"id": 102, "updated_at": "2026-12-30T05:10:00Z", "body": body_two},
        ]
        recalled = ci_dogfood.recall_from_comments(api_comments)
        self.assertEqual(recalled["comment_count"], 1)
        self.assertEqual(recalled["run_count"], 2)
        self.assertEqual(recalled["comments"][0]["comment_id"], 102)
        self.assertEqual(
            [r["commit"][:8] for r in recalled["comments"][0]["history"]],
            ["11111111", "22222222"],
        )

    def test_cli_render_and_recall_files(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rec = root / "record.json"
            comment_md = root / "comment.md"
            api_json = root / "comments.json"
            self.assertEqual(
                ci_dogfood.main(["run", "--commit", "abc123", "--pr", "12", "--out", str(rec)]), 0
            )
            self.assertEqual(
                ci_dogfood.main(["render", "--record", str(rec), "--out", str(comment_md)]), 0
            )
            api_json.write_text(
                json.dumps([{"id": 7, "updated_at": "2026-12-30T06:00:00Z", "body": comment_md.read_text()}]),
                encoding="utf-8",
            )
            self.assertEqual(ci_dogfood.main(["recall", "--input", str(api_json)]), 0)
