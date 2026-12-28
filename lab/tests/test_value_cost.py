"""Checks on the frozen experiment 68 grid, controls and reversal under shift."""

from itertools import product
import json
import unittest
from unittest.mock import patch

from lab.studies import value_cost as cost


class ValueCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = cost.run()

    def test_grid_and_probability_mass(self):
        for keys, _, _ in cost.POLICIES.values():
            prices = {prices for _, _, prices in cost._prices(keys)}
            self.assertEqual(len(prices), 31)
            for ratio in (2, 8):
                self.assertEqual(sum(p.count(ratio) == 1 for p in prices), 5)
                self.assertEqual(sum(p.count(ratio) == 2 for p in prices), 10)
            cases = [dict(zip(keys, bits)) for bits in product((0, 1), repeat=5)]
            weights = cost._weights(keys, cases)
            for mix, first in zip(cost.MIXES, (5, 1, 9)):
                self.assertEqual(sum(weights[mix]), 100000)
                self.assertEqual(sum(weights[mix][16:]), first * 10000)

    def test_controls_and_fair_prior_bound(self):
        panels = self.report["policies"]
        self.assertEqual(panels["all_required"]["mixes"]["uniform"]["ties"], 31)
        for panel in panels.values():
            uniform = panel["mixes"]["uniform"]
            self.assertEqual(uniform["losses"], 0)
            self.assertEqual(uniform["means"]["fixed"], uniform["means"]["refit"])
            self.assertEqual(uniform["by_ratio_pct"]["1"], 0)
            self.assertFalse(panel["retain"])
            for mix in panel["mixes"].values():
                self.assertEqual(mix["wins"] + mix["ties"] + mix["losses"], 31)
                self.assertLessEqual(mix["means"]["refit"]["cost"], mix["means"]["fixed"]["cost"])
        # Experiment 65: route plus 1.5 branch reads per history at unit prices.
        unit = next(cost._sweep(*cost.POLICIES["fast_track"]))
        self.assertEqual(unit["planner"], (250000, 250000))
        self.assertEqual(unit["fixed"], unit["planner"])

    def test_shift_can_reverse_the_advantage(self):
        nested = self.report["policies"]["nested_release"]["mixes"]
        self.assertEqual(nested["uniform"]["wins"], 3)
        self.assertEqual(nested["rare_first"]["wins"], 3)
        self.assertEqual(nested["frequent_first"]["losses"], 3)
        worst = nested["frequent_first"]["worst"]
        self.assertEqual(worst["expensive"], ["production", "board"])
        self.assertEqual(worst["cost"], {"planner": 15.178, "fixed": 11.38, "refit": 11.38})

    def test_bad_verdict_blocks_report(self):
        with patch.object(cost, "follow", return_value=("unknown", [])):
            with self.assertRaisesRegex(ValueError, "Invalid execution"):
                cost.run()

    def test_reproducible_json(self):
        self.assertEqual(json.loads(json.dumps(self.report, allow_nan=False)), cost.run())
