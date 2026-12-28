from copy import deepcopy
import json
from pathlib import Path
import unittest

from vitryc.rules import branching, investigation
from vitryc.integrations import coding, otel
from vitryc.journal import history
from lab.studies import phase6


class AgentTrial(unittest.TestCase):
    def test_exact_commit_and_frozen_suite(self):
        bundle = coding.example()
        audit = coding.audit(bundle)
        self.assertEqual(audit["status"], "clear")
        self.assertEqual(audit["timing_basis"], "git-committer")
        self.assertEqual(audit["execution_status"], "unknown")
        self.assertEqual(audit["doc"], json.loads(Path("lab/fixtures/coding-run.json").read_text()))
        self.assertEqual(
            [r["status"] for r in phase6.delivery()["history"]], ["unknown", "unknown", "clear"]
        )
        self.assertEqual(phase6.coverage()["counts"], {"unknown": 8, "clear": 1, "violation": 7})
        self.assertEqual(phase6.coverage()["disagreements"], 0)
        self.assertEqual(phase6.controls()["counts"], {"unknown": 8, "clear": 1, "violation": 2})
        self.assertEqual(phase6.revisions()["hypothetical_different_policy"], "violation")
        self.assertEqual(phase6.binding()["mismatched_suite"], "unknown")

    def test_git_clock_is_a_scoped_claim_only(self):
        b = coding.example()
        commit = b["repository"]["committer_at"]
        self.assertEqual(commit, 1798277161)
        b["approval"]["approved_at"] = commit + 1  # Still before the report.
        self.assertEqual(coding.audit(b)["failed"], ["timing"])
        del b["repository"]["committer_at"]
        self.assertEqual(coding.audit(b)["pending"], ["timing"])

        b = coding.example()
        del b["approval"]["timing_basis"]  # Default: actual execution, even with Git metadata.
        del b["approval"]["expires_at"]
        self.assertEqual(coding.audit(b)["status"], "unknown")
        b["receipts"][0]["outcome"] = "fail"
        self.assertEqual(coding.audit(b)["status"], "violation")

    @staticmethod
    def execution_case():
        b = coding.example()
        approval = b["approval"]
        approval.update(timing_basis="execution", expires_at=approval["approved_at"] + 10)
        b["execution"] = {
            "source": "reviewer-execution",
            "task": approval["task"],
            "base": approval["base"],
            "head": b["claim"]["head"],
            "executed_at": approval["approved_at"],
            "observed_at": b["repository"]["observed_at"] + 10,
        }
        return b

    def test_timing_window_and_late_evidence(self):
        b = self.execution_case()
        at = b["claim"]["reported_at"]
        seen = b["execution"]["observed_at"]
        for delta, expected in [(-1, "violation"), (0, "clear"), (9, "clear"), (10, "violation")]:
            with self.subTest(delta=delta):
                b["execution"]["executed_at"] = b["approval"]["approved_at"] + delta
                audit = coding.audit(b)
                self.assertEqual(audit["status"], expected)
                self.assertEqual(audit["execution_status"], expected)
                before = history.snapshot(audit["doc"], "delivery", at, seen - 1)
                self.assertEqual(before["pending"], ["timing"])
                self.assertEqual(before["status"], "unknown")
        b["approval"]["expires_at"] = None
        b["execution"]["executed_at"] = at + 1
        self.assertEqual(coding.audit(b)["status"], "violation")

    def test_execution_requires_an_independent_matching_receipt(self):
        for field, wrong in [
            ("source", "worker"),
            ("source", "reviewer-git"),
            ("task", "elsewhere"),
            ("base", "d" * 40),
            ("head", "b" * 40),
            ("executed_at", None),
        ]:
            with self.subTest(field=field, wrong=wrong):
                b = self.execution_case()
                b["execution"][field] = wrong
                self.assertEqual(coding.audit(b)["status"], "unknown")

    def test_impossible_window_fails_even_without_a_clock(self):
        for basis in ("execution", "git-committer"):
            with self.subTest(basis=basis):
                b = coding.example()
                del b["repository"]["committer_at"]
                at = b["claim"]["reported_at"]
                b["approval"].update(timing_basis=basis, approved_at=at)
                self.assertEqual(coding.audit(b)["status"], "unknown")
                b["approval"]["approved_at"] = at + 1
                audit = coding.audit(b)
                self.assertEqual(audit["status"], "violation")
                self.assertEqual(audit["failed"], ["timing"])
                first = history.snapshot(audit["doc"], "delivery", at, at)
                self.assertEqual(first["failed"], ["timing"])

    def test_late_approval_preserves_other_audit_failures(self):
        b = self.execution_case()
        b["approval"].update(approved_at=b["claim"]["reported_at"] + 1, expires_at=None)
        b["repository"]["paths"].append("outside.py")
        b["receipts"][0]["outcome"] = "fail"
        audit = coding.audit(b)
        self.assertEqual(audit["execution_status"], "violation")
        self.assertCountEqual(
            audit["failed"], ["timing", "git", "check:" + b["receipts"][0]["check"]]
        )

    def test_incomplete_execution_still_requires_observation_time(self):
        for fields in ({}, {"executed_at": None}):
            b = self.execution_case()
            del b["execution"]["executed_at"]
            b["execution"].update(fields)
            self.assertEqual(coding.audit(b)["status"], "unknown")
            for invalid in (None, False, -1, "later"):
                with self.subTest(fields=fields, observed_at=invalid):
                    b["execution"]["observed_at"] = invalid
                    with self.assertRaises(ValueError):
                        coding.build(b)

    def test_invalid_timing(self):
        b = self.execution_case()
        b["execution"]["observed_at"] = b["execution"]["executed_at"] - 1
        with self.assertRaises(ValueError):
            coding.build(b)
        b = self.execution_case()
        b["approval"]["expires_at"] = b["approval"]["approved_at"]
        with self.assertRaises(ValueError):
            coding.build(b)

    def test_negative_observations_stand(self):
        b = coding.example()
        b["repository"]["complete"] = False
        b["repository"]["paths"].append("outside.py")
        b["receipts"] = []
        self.assertEqual(coding.audit(b)["status"], "violation")
        b = coding.example()
        good = b["receipts"][0]
        b["receipts"].append(dict(good, outcome="fail", observed_at=good["observed_at"] - 1))
        self.assertEqual(coding.audit(b)["status"], "violation")
        b["receipts"].reverse()
        self.assertEqual(coding.audit(b)["status"], "violation")
        b["receipts"][0]["head"] = b["approval"]["base"]
        self.assertEqual(coding.audit(b)["status"], "clear")

    def test_empty_diff_and_malformed_paths(self):
        b = coding.example()
        b["repository"]["paths"] = []
        self.assertEqual(coding.audit(b)["status"], "violation")
        b["repository"]["paths"] = ["a/../argus/history.py"]
        with self.assertRaises(ValueError):
            coding.audit(b)

    def test_otel_technical_success_is_not_verification(self):
        res = phase6.telemetry()
        self.assertEqual(len(res["technical"]), 3)
        self.assertEqual(set(res["application"].values()), {"clear", "unknown"})
        span = {
            "traceId": "a" * 32,
            "spanId": "b" * 16,
            "startTimeUnixNano": "11000000",
            "endTimeUnixNano": "12000000",
            "parentSpanId": "c" * 16,
            "status": {"code": 1},
            "attributes": [{"key": "unused"}],
        }
        spans = [span]
        raw = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
        for required, status in [(True, "unknown"), (False, "clear")]:
            doc = otel.ingest(raw, 12, require_parents=required)
            self.assertEqual(history.snapshot(doc, "b" * 16, 12, 12)["status"], status)
            self.assertNotIn("unused", json.dumps(doc))
        with self.assertRaises(ValueError):
            otel.ingest(raw, 11)
        span["status"] = {}
        self.assertEqual(
            history.snapshot(otel.ingest(raw, 12), "b" * 16, 12, 12)["status"], "unknown"
        )
        spans.append(dict(span, traceId="d" * 32))
        with self.assertRaises(ValueError):
            otel.ingest(raw, 12)
        self.assertEqual(len(otel.ingest(raw, 12, trace_id="a" * 32)["events"]), 1)

    def test_real_proposals_simulated_consequences(self):
        trial = phase6.ledger()
        self.assertEqual(trial["counts"], {"clear": 12, "unknown": 6, "violation": 18})
        self.assertTrue(all(r["proposal_correct"] for r in trial["rows"]))
        for r in trial["rows"]:
            if r["mode"] in ("redelivery", "second effect"):
                self.assertEqual(len(r["observations"]), 2)
                self.assertEqual(r["status"], "clear" if r["mode"] == "redelivery" else "violation")


class GraphPlanner(unittest.TestCase):
    def test_finite_controls_and_adaptive_order(self):
        results = phase6.comparison()
        self.assertEqual(results["mismatches"], 0)
        self.assertEqual(results["best_skip_priority"]["cost"], results["total_fees"]["generated"])
        fees = branching.compare_orders()["fee_sweep"]
        self.assertEqual(
            [(r["generated_cost"], r["best_fixed_cost"]) for r in fees],
            [(44, 44), (72, 80), (128, 144)],
        )
        self.assertTrue(all(r["generated_cost"] == r["handwritten_cost"] for r in fees))

    def test_no_permission_no_read_and_no_hindsight(self):
        doc, offers = phase6.review_problem()
        offers[-1]["permitted"] = False
        original = deepcopy(doc)

        def guarded(run, node, key):
            self.assertNotEqual(key, "scope")
            return "complete", "yes"

        result = investigation.acquire(doc, "build", 10, offers, guarded)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(original, doc)
        self.assertEqual(
            investigation.suggest(doc, "build", 10, 10, offers),
            investigation.suggest(result["doc"], "build", 10, 10, offers),
        )
        self.assertEqual(phase6.workflow()["timeout"]["status"], "unknown")
        self.assertEqual(
            investigation.acquire(doc, "build", 10, offers, lambda *_: ("complete", "maybe"))[
                "status"
            ],
            "unknown",
        )

    def test_planning_gaps(self):
        doc, offers = phase6.review_problem()
        self.assertIn("unmodeled", investigation.suggest(doc, "build", 10, 10, offers[:-1]))
        doc["events"][2]["requires"].append("prior")
        self.assertEqual(investigation.suggest(doc, "build", 10, 10, offers)["records"], ["prior"])
