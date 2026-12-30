import unittest

from vitryc import evaluate_order
from vitryc.rules.policy import evaluate


class OrderProfile(unittest.TestCase):
    def test_profile_is_explicit_and_rejects_out_of_domain_inputs(self):
        rules = [["edge", "lt", "a", "b"], ["back", "le", "b", "a"]]
        self.assertEqual(evaluate_order(rules, {})["status"], "violation")
        for value in (True, -1, 2**256, "100", 1.0):
            with self.assertRaises(ValueError):
                evaluate_order(rules, {"a": value})
        for invalid in ([["sum", "sum_le", "a", "b"]], [["edge", "lt", k, "z"] for k in "abcdef"]):
            with self.assertRaises(ValueError):
                evaluate_order(invalid, {})

    def test_unbounded_witness_and_unmodified_history(self):
        a = 2**256 - 1
        rules = [["gap", "lt", "x", "y"], ["bound", "lt", "y", "z"]]
        known = {"x": a - 1, "z": a}
        self.assertEqual(evaluate(rules, known)["status"], "unknown")
        self.assertEqual(evaluate_order(rules, known)["status"], "violation")
        mixed = evaluate_order(rules, {"x": a})
        self.assertEqual(mixed["status"], "unknown")
        self.assertGreater(mixed["witnesses"]["clear"]["y"], a)
        self.assertEqual(set(mixed["witnesses"]), {"clear", "violation"})
