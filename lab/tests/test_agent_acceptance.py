"""Reviewer-owned acceptance checks for GX-55. Frozen before the worker sees the task."""

from copy import deepcopy
import unittest

from vitryc.journal.history import compare
from lab.studies.phase5 import refund


class AcceptanceTests(unittest.TestCase):
    def test_new_arrival(self):
        self.assertEqual(
            compare(refund(), "settle", 41, 43, 50),
            {"before": "unknown", "after": "clear", "added": ["review"], "revised": []},
        )

    def test_later_correction(self):
        self.assertEqual(
            compare(refund(), "settle", 41, 50, 70),
            {"before": "clear", "after": "violation", "added": [], "revised": ["review"]},
        )

    def test_diff_entire_slice_including_context_without_future_leak(self):
        doc = refund()
        doc["events"].reverse()
        saved = deepcopy(doc)
        self.assertEqual(
            compare(doc, "request", 30, 10, 69),
            {
                "before": "clear",
                "after": "clear",
                "added": ["ledger", "review", "submit", "tag"],
                "revised": [],
            },
        )
        self.assertEqual(doc, saved)

    def test_same_facts_new_version_and_equal_cut(self):
        doc = refund()
        doc["events"].append(dict(doc["events"][0], seen=75))
        self.assertEqual(compare(doc, "settle", 41, 50, 75)["revised"], ["request", "review"])
        self.assertEqual(compare(doc, "settle", 41, 75, 75)["revised"], [])

    def test_reversed_and_invalid_cutoffs_rejected(self):
        for args in [(41, 70, 50), (41, True, 50), (-1, 43, 50), (41, 0, 1.1)]:
            with self.assertRaises(ValueError):
                compare(refund(), "settle", *args)
