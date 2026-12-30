"""A decision flip, independent support and a changed path are separate observations."""

from dataclasses import replace
from unittest import TestCase

from examples.release_agent import baseline, experiment
from vitryc.execution import ExecutionStore
from vitryc.sdk.differential import compare


class Differential(TestCase):
    def setUp(self):
        self.store = ExecutionStore()
        self.addCleanup(self.store.close)

    def test_replay_and_correction(self):
        root, control, edited = experiment(self.store)["runs"]
        self.assertEqual(
            [r["support"] for r in [root, control, edited]],
            ["contradicted", "contradicted", "supported"],
        )
        self.assertEqual(control["changed"], dict(decision=False, support=False, path=False))
        self.assertEqual(edited["changed"], dict(decision=True, support=True, path=True))
        self.assertEqual(edited["path"][-1]["name"], "review_queue")

    def test_knowledge_cut_and_untrusted_labels(self):
        client, q, evidence, root = baseline(self.store)
        root.evidence_status = "clear"
        for clock, expected in [(21, "unknown"), (25, "supported"), (30, "contradicted")]:
            report = compare(client, replace(q, known=clock), evidence, root)
            self.assertEqual(report["runs"][0]["support"], expected)
        self.assertEqual(root.evidence_status, "clear")
        with self.assertRaises(ValueError):
            compare(client, q, {**evidence, "run": "other"}, root)

    def test_partial_and_unrelated_results_do_not_pass(self):
        client, q, evidence, root = baseline(self.store)
        branch = replace(
            root,
            id="x",
            parent_run_id=root.id,
            mode="reexecution",
            forked_from_span_id=root.spans[0].id,
            decision="hold",
            spans=[replace(s, run_id="x") for s in root.spans],
        )
        for trial in [
            replace(branch, mode="simulation", name=f"{root.name} (simulation)"),
            replace(branch, status="blocked"),
            replace(branch, finished_at=None),
            replace(branch, status="error"),
        ]:
            row = compare(client, q, evidence, root, trial)["runs"][1]
            self.assertEqual(row["support"], "unknown")
            self.assertEqual(row["changed"], dict(decision=None, support=None, path=None))
        named = replace(
            branch, name="Test correction", metadata={**branch.metadata, "vitryc_runner": root.name}
        )
        self.assertEqual(
            compare(client, q, evidence, root, named)["runs"][1]["support"], "supported"
        )
        for trial in [
            replace(branch, parent_run_id="other"),
            replace(named, forked_from_span_id="other"),
            replace(branch, metadata={}),
            replace(branch, spans=branch.spans * 2),
        ]:
            with self.assertRaises(ValueError):
                compare(client, q, evidence, root, trial)
