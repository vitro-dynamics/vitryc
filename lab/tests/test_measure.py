"""Reproduce the frozen replay without a live API or participants."""

import unittest
from lab.studies.measure import benchmark


class Replay(unittest.TestCase):
    def test_complete_comparison_and_permissions(self):
        report = benchmark()
        for panel in ("external", "branch", "withheld"):
            result = report[panel]
            self.assertEqual(len(result["attempts"]), result["cases"])
            for row in result["attempts"]:
                for method in result["results"]:
                    self.assertEqual(row[method]["status"], row["truth"])
                    reads = row[method]["reads"]
                    self.assertEqual(len(reads), len(set(reads)))
                    if panel == "withheld":
                        self.assertNotIn("route", reads)
        self.assertEqual(report["external"]["cases"], 60)
        self.assertEqual(report["external"]["fit_cases"], 30)
        self.assertEqual(report["external"]["results"]["planner"]["reads"], 153)
        self.assertFalse(report["external"]["threshold_met"])
