"""Invented pairs only: check accounting, dilution and fail-closed shadow gates."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from vitryc.pilot_metrics import evaluate


EXAMPLE = Path(__file__).resolve().parents[3] / "examples/evaluation/pilot-metrics.json"


class PilotMetricsTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_charges_rework_fees_and_false_alarms_even_after_correction(self):
        score = evaluate(self.doc)
        self.assertEqual(score["decision"], "hold")
        self.assertEqual(score["paired_active_s_saved"]["mean"], 180)
        self.assertAlmostEqual(score["paired_active_s_saved"]["standard_error"], 60)
        arm = score["assisted"]
        self.assertEqual((arm["intervened"], arm["reopened"], arm["wrong_violations"]), (1, 1, 1))
        self.assertEqual(arm["intervention_usd_on_false_alarm_cases"], 3)
        self.assertEqual(arm["totals"]["requests"], 18)
        self.assertEqual(arm["p95_verification_ms"], 800)
        # Per 3 cases: $27 labor, $2 intervention, $0.30 APIs, $4.20 fixed.
        self.assertEqual(arm["usd_per_error_detected"], 33.5)
        self.assertEqual(arm["usd_per_verified"], 16.75)
        projection = score["projection"]
        self.assertEqual(projection["net_capacity_usd"], 1000)
        self.assertEqual(projection["net_usd_if_no_active_time_saved"], -2600)
        self.assertEqual(projection["break_even_active_s_saved_per_case"], 130)
        self.assertEqual(projection["break_even_cases_over_horizon"], 753)
        self.assertFalse(score["gates"]["at_least_25_pct_effort_saved"])
        self.assertIsNone(projection["incremental_usd_per_extra_error_detected"])
        self.doc["pairs"][1]["baseline"].update(initial="unknown", final="unknown")
        projection = evaluate(self.doc)["projection"]
        self.assertEqual(projection["incremental_usd_per_extra_error_detected"], -2.5)

    def test_exact_thresholds_with_mock_shadow_flag(self):
        doc = self.doc
        doc["assisted"] = dict(doc["baseline"])
        pair = doc["pairs"][1]
        pair["assisted"].update(review_s=540, evidence_usd_micros=0)
        doc["assigned"] = 20
        doc["pairs"] = [deepcopy(pair) for _ in range(20)]
        for slot, item in enumerate(doc["pairs"], 1):
            item["slot"] = slot
            if slot % 2:
                item["reference"] = "clear"
                for arm in ("baseline", "assisted"):
                    item[arm].update(initial="clear", final="clear")
        self.assertEqual(evaluate(doc)["decision"], "hold")
        doc["evidence"] = "reported_shadow"
        self.assertEqual(evaluate(doc)["decision"], "consider_larger_shadow")
        doc["assisted"]["monthly_fee_cents"] = 60000
        score = evaluate(doc)
        self.assertEqual(score["projection"]["break_even_cases_over_horizon"], 1200)
        self.assertFalse(score["gates"]["positive_net"])
        self.assertEqual(score["decision"], "hold")

    def test_unknown_is_not_success_and_no_positive_margin(self):
        self.doc["assigned"] = 1
        self.doc["pairs"] = [self.doc["pairs"][-1]]
        pair = self.doc["pairs"][0]
        pair["slot"] = 1
        pair["assisted"].update(initial="clear", reopen_s=240)
        score = evaluate(self.doc)
        self.assertFalse(score["gates"]["zero_wrong_clears"])
        self.assertIsNone(score["paired_active_s_saved"]["standard_error"])
        self.assertIsNone(score["assisted"]["usd_per_verified"])
        self.assertIsNone(score["assisted"]["usd_per_error_detected"])
        self.assertIsNone(score["projection"]["break_even_cases_over_horizon"])

    def test_dropout_and_missed_error_stay_in_denominator(self):
        row = self.doc["pairs"][1]["assisted"]
        row.update(initial="abandoned", final="abandoned", verification_ms=2001)
        score = evaluate(self.doc)
        self.assertEqual(score["assigned"], 3)
        self.assertEqual(score["assisted"]["active_s"], 1620)
        for gate in ("no_abandonment", "no_fewer_detections", "within_latency_budget"):
            self.assertFalse(score["gates"][gate])

    def test_reject_incomplete_duplicate_unmetered_or_identifying_fields(self):
        for mutation in (
            lambda d: d["pairs"].pop(),
            lambda d: d["pairs"][1].update(slot=1),
            lambda d: d["pairs"][0].update(reference="abandoned"),
            lambda d: d["pairs"][0]["assisted"].update(reopen_s=0),
            lambda d: d["baseline"].pop("monthly_maintenance_min"),
            lambda d: d["pairs"][1]["baseline"].update(email="redacted"),
            lambda d: d.update(months=True),
            lambda d: d.update(cases_per_month=0),
            lambda d: d["assisted"].update(monthly_fee_cents=-1),
            lambda d: d["pairs"][0]["baseline"].update(review_s=float("nan")),
        ):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                mutation(doc)
                evaluate(doc)

    def test_module_cli(self):
        cmd = [sys.executable, "-m", "vitryc.pilot_metrics"]
        self.assertEqual(json.loads(subprocess.check_output([*cmd, EXAMPLE])), evaluate(self.doc))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text('{"assigned": 1, "assigned": 2}', encoding="utf-8")
            result = subprocess.run([*cmd, path], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("duplicate JSON key", result.stderr)
            self.assertEqual(result.stdout, "")
