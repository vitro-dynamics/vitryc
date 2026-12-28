"""Evidence controls and benchmark invariants; no weights or ML runtime required."""

from collections import Counter
from unittest import TestCase

from neural_lab.evidence import check_binding
from tools.model_checks.check_domains import forecast, gate
from tools.model_checks.domain_cases import DOMAINS, roster


class DomainChecks(TestCase):
    def test_exact_binding_or_withhold(self):
        self.assertEqual(check_binding("ID-02", "ID-02", available=True), "matched")
        self.assertEqual(check_binding("ID-02", "id-02", available=True), "wrong_subject")
        self.assertEqual(check_binding("ID-02", "ID-2", available=True), "wrong_subject")
        self.assertEqual(check_binding("ID-02", None, available=True), "unavailable")
        self.assertEqual(check_binding("ID-02", "ID-02", available=False), "unavailable")
        for value in ("", " ID-02", None):
            with self.assertRaises(ValueError):
                check_binding(value, "ID-02", available=True)
        with self.assertRaises(ValueError):
            check_binding("ID-02", "ID-02", available="false")

    def test_fold_boundaries(self):
        data = roster()
        self.assertEqual(len(set(r["text"] for r in data)), 864)
        for fold in range(4):
            sources = {r["domain"] for r in data if r["fold"] != fold and r["split"] != "test"}
            test = [r for r in data if r["fold"] == fold and r["split"] == "test"]
            self.assertEqual(len(sources), 9)
            self.assertEqual(set(DOMAINS) - sources, {r["domain"] for r in test})
            self.assertEqual(Counter(r["gold"] for r in test), dict.fromkeys("ABC", 24))

    def test_warning_ties_and_promotion(self):
        result = forecast([0.5] * 8, [1, 0] * 4)
        self.assertEqual(result, dict(auc=0.5, brier=0.25, top_quarter_recall=0.25))
        self.assertTrue(gate("ABC", "BBC", "ABC"))
        self.assertFalse(gate("ABC", "BBC", "ABA"))
        self.assertFalse(gate("ABC", "BBC", "ABB"))
