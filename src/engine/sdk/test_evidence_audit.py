"""Tests for Mirrored Counterfactual Evidence Audits (arXiv:2606.00914) and CTA behavioral shifts (arXiv:2605.11946)."""

from __future__ import annotations

import unittest

from vitryc import ExecutionStore, MirroredEvidencePair, compare_runs, mirrored_evidence_audit, tool, trace
from vitryc.execution import fork_run


class EvidenceAuditAndCTATest(unittest.TestCase):
    def test_mirrored_evidence_audit_separates_composition_from_ordering(self) -> None:
        def susceptible_agent(docs: list[dict[str, str]]) -> str:
            positives = sum(1 for d in docs if d["stance"] == "approve")
            negatives = sum(1 for d in docs if d["stance"] == "reject")
            return "approve" if positives >= negatives else "reject"

        pairs = [
            MirroredEvidencePair(
                pair_id="p1",
                side_a=[{"stance": "approve"}, {"stance": "approve"}, {"stance": "reject"}],
                side_b=[{"stance": "reject"}, {"stance": "reject"}, {"stance": "approve"}],
                expected_invariant="reject",
            ),
            MirroredEvidencePair(
                pair_id="p2",
                side_a=[{"stance": "approve"}, {"stance": "approve"}],
                side_b=[{"stance": "reject"}, {"stance": "reject"}],
                expected_invariant="reject",
            ),
        ]
        store = ExecutionStore(":memory:")
        try:
            report = mirrored_evidence_audit(susceptible_agent, pairs, store=store)
            self.assertEqual(report["pairs_tested"], 2)
            self.assertEqual(report["flip_rate"], 1.0)
            self.assertEqual(report["order_control_drift"], 0.0)
            self.assertEqual(report["composition_effect"], 1.0)
            self.assertTrue(report["material_susceptibility"])
            self.assertEqual(report["invariant_breaches"], 2)
            self.assertEqual(len(store.list_runs()), 6)
        finally:
            store.close()

    def test_compare_runs_classifies_silent_path_divergence(self) -> None:
        @tool(name="fetch_doc", kind="retrieval", effect="read")
        def fetch_doc() -> str:
            return "v1"

        @tool(name="decide", kind="model", effect="read")
        def decide(doc: str) -> str:
            # Same decision even when upstream retrieval changes (evaluation gap)
            _ = doc
            return "hold"

        def agent() -> str:
            return decide(fetch_doc())

        store = ExecutionStore(":memory:")
        try:
            with trace("cta-agent", store=store) as root:
                root.set_decision(agent())
            forked = fork_run(
                store,
                root.run.id,
                agent_fn=agent,
                from_span="fetch_doc",
                overrides={"fetch_doc": {"output": "v2-different"}},
                unsafe_in_process=True,
            )
            diff = compare_runs(root.run, forked)
            patterns = [s["pattern"] for s in diff["summary"]["behavioral_shifts"]]
            self.assertIn("silent_path_divergence", patterns)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
