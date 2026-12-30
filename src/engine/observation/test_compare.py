"""Differences in host observations are not decisions about external outcomes."""

import unittest

from vitryc import Observer, compare_traces


class TraceComparison(unittest.TestCase):
    def test_same_reply_does_not_hide_a_changed_tool_result(self):
        def run(value):
            ob = Observer("lookup")
            ob.call("a", "lookup", {"item": 1})
            ob.result("a", "lookup", value)
            ob.neural({"test": value})
            ob.finish(b"same")
            return ob.export()

        a, b = run(1), run(2)
        delta = compare_traces(
            a, b, before_checkpoint=a["checkpoint"], after_checkpoint=b["checkpoint"]
        )
        self.assertEqual(delta["response_bytes"], "same")
        self.assertEqual(delta["neural_commitments"], "different")
        self.assertEqual(delta["first_different_step"], 2)
        self.assertEqual(delta["attempt_changes"], [{"attempt": "a", "changed": ["result"]}])
        with self.assertRaises(ValueError):
            compare_traces(a, b, after_checkpoint=a["checkpoint"])
        b["events"][1]["ok"] = False
        with self.assertRaises(ValueError):
            compare_traces(a, b)

    def test_reordered_returns_are_not_reattributed(self):
        def trace(order):
            ob = Observer(order)
            for key in "ab":
                ob.call(key, "read", {})
            for key in order:
                ob.result(key, "read", key)
            return ob.export()

        a, b = trace("ab"), trace("ba")
        diff = compare_traces(a, b)
        self.assertFalse(diff["same_run_id"])
        self.assertEqual(diff["attempt_changes"], [])
        self.assertEqual(diff["first_different_step"], 3)
        self.assertEqual(diff["response_bytes"], "unobserved")
        self.assertEqual(diff["neural_commitments"], "unobserved")
        self.assertIsNone(compare_traces(a, a)["first_different_step"])

    def test_prefix_recovered_from_a_pending_attempt(self):
        ob = Observer("job")
        ob.call("a", "lookup", {})
        early = ob.export()
        ob.result("a", "lookup", None, ok=False)
        diff = compare_traces(early, ob.export())
        self.assertEqual(diff["pending_before"], ["a"])
        self.assertEqual(diff["pending_after"], [])
        self.assertEqual(
            diff["attempt_changes"], [{"attempt": "a", "changed": ["result_observed"]}]
        )
