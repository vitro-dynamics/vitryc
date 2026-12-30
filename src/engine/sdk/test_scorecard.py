from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc, score_answers


class Scorecard(unittest.TestCase):
    def test_separate_truth_coverage_and_procedure(self):
        def attempt(key, outcome, verdict, process=None):
            return dict(
                id=key,
                model="model",
                outcome=outcome,
                verdict=verdict,
                process=process,
                diagnostic="example",
            )

        rows = [
            attempt("a", "correct", "refuted", False),
            attempt("b", "wrong", "established", True),
            attempt("c", "ungraded", "unknown"),
            attempt("d", "no_answer", "unknown"),
        ]
        score = score_answers(rows)["overall"]
        self.assertEqual(score["correctness"], dict(n=1, of=2, percent=50))
        self.assertEqual(score["all_answer_bounds_pct"], [33.33, 66.67])
        self.assertEqual(score["evidence"]["coverage"]["of"], 3)
        self.assertEqual(score["answered"]["percent"], 75)
        self.assertEqual(score["correct_answers_refuted"]["n"], 1)
        self.assertEqual(score["wrong_answers"]["incorrectly_supported"], 1)
        self.assertEqual(score["wrong_but_process_passed"], 1)
        self.assertEqual(score["correct_but_process_failed"], 1)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            score_answers(rows + rows)
        self.assertIsNone(score_answers([])["overall"]["correctness"]["percent"])

    def test_task_roster_binds_visible_prefix_not_later_evidence(self):
        with TemporaryDirectory() as folder:
            client = Vitryc.init(Path(folder) / "project")
            task = client.tasks.create(
                "a",
                contract="publish-v1",
                pin=client.contract_pin("publish-v1"),
                at=20,
                model="demo",
            )
            task.claim("violation", actor="host", known=20, request="claim", expected_version=1)
            self.assertIsNone(client.tasks.scorecard(known=20)["overall"]["correctness"]["percent"])
            refs = client.tasks.reference_template(known=20)
            refs["tasks"]["a"]["expected"] = "violation"
            task.escalate("manual", known=22, request="m", expected_version=2)
            result = client.tasks.scorecard(known=20, references=refs)["overall"]
            self.assertEqual(result["correctness"]["percent"], 100)
            self.assertEqual(result["evidence"]["unknown"], 1)
            with self.assertRaises(ValueError):
                client.tasks.scorecard(known=22, references=refs)
            with self.assertRaises(ValueError):
                client.tasks.scorecard(known=20, references=dict(known=20, tasks={}))
            refs["tasks"]["a"]["pin"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "version"):
                client.tasks.scorecard(known=20, references=refs)
