"""Exercise the offline workflows, persisted spans and independent claim receipts together."""

from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.integrations.outcome_review import run
from vitryc import ExecutionStore
from vitryc.sdk.claims import review_claim
from vitryc.sdk.differential import measured


class OutcomeReview(TestCase):
    def test_same_proposals_different_observed_outcomes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with redirect_stdout(StringIO()):
                run(root)
            with closing(ExecutionStore(root / "runs.sqlite3")) as store:
                runs = [store.get_run(row["id"]) for row in store.list_runs()]

            observed = []
            for recording in runs:
                with self.subTest(run=recording.id):
                    self.assertTrue(measured(recording))
                    self.assertEqual(recording.mode, "recorded")
                    self.assertIsNone(recording.parent_run_id)
                    folder = root / "reviews" / recording.id
                    request = json.loads((folder / "request.json").read_bytes())
                    snapshot = json.loads((folder / "snapshot.json").read_bytes())
                    saved = (folder / "review.json").read_bytes()
                    review = review_claim(request, snapshot, check=saved)
                    self.assertEqual(request["expected"]["subject"], recording.id)
                    self.assertEqual(snapshot["record"]["ref"], request["expected"])
                    self.assertEqual(request["proposal"], recording.decision)
                    agent = [s.output for s in recording.spans if s.kind == "agent"]
                    self.assertEqual(agent, [recording.decision])

                    spans = {s.name: s.output for s in recording.spans}
                    if recording.name == "code":
                        fact = spans["run_tests"]["exit_code"]
                        self.assertIn("smoke passed", spans["run_tests"]["stdout"])
                        if fact:
                            self.assertIn("AssertionError", spans["run_tests"]["stderr"])
                    elif recording.name == "ops":
                        fact = spans["read_back"]
                    else:
                        fact = spans["reconcile"]
                    self.assertEqual(snapshot["fields"][request["field"]], fact)
                    observed.append((recording.name, recording.decision, fact, review["reason"]))

            self.assertCountEqual(
                observed,
                [
                    ("code", "passed", 0, "supported"),
                    ("code", "passed", 1, "contradicted"),
                    ("ops", "restored", "build-42", "supported"),
                    ("ops", "restored", "build-41", "contradicted"),
                    ("financial", "paid", 1000, "supported"),
                    ("financial", "paid", 750, "contradicted"),
                ],
            )
