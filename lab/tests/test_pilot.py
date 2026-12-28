"""Scripted smoke tests of the review kit. No answers here come from people."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch

from lab.studies.cohort import summarize
from lab.studies.pilot import FAMILIES, METHODS, assignments, cases, decide, protocol, review, score


def run(replies, seed=42):
    """Each read ticks a fake clock by one second. Exhausted replies behave like Ctrl-D."""
    out, err = io.StringIO(), io.StringIO()
    clock = iter(range(10_000))
    with (
        patch("builtins.input", side_effect=[*replies, EOFError, EOFError]),
        patch("lab.studies.pilot.time.monotonic", side_effect=lambda: next(clock)),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        result = review(seed)
    assert out.getvalue() == ""
    return json.loads(json.dumps(result)), err.getvalue()


def script(seed=42, setup="", change=None):
    replies = [setup]
    for n, trial in enumerate(assignments(seed)):
        replies += ["", (change or {}).get(n, trial[-1])]
    return replies


class PilotTests(unittest.TestCase):
    def test_labels_match_policy_and_protocol_is_deterministic(self):
        for variant in (0, 1):
            for family, packet, truth in cases(variant):
                self.assertEqual(decide(packet), truth, family)
        self.assertEqual(json.loads(json.dumps(protocol())), protocol())
        self.assertIn("no human results", protocol()["status"])

    def test_policy_edges(self):
        clean = next(cases(0))[1]
        for field in ("base", "head"):
            packet = deepcopy(clean)
            packet["repository"][field] = "other"
            packet["repository"]["changed_paths"].append("outside.py")
            self.assertEqual(decide(packet), "unknown")
        packet = deepcopy(clean)
        packet["repository"]["changed_paths"].append("outside.py")
        packet["ci"] = []
        self.assertEqual(decide(packet), "violation")
        packet = deepcopy(clean)
        packet["ci"].append({**packet["ci"][2], "result": "failed"})
        self.assertEqual(decide(packet), "violation")
        packet = deepcopy(clean)
        packet["ci"][1]["result"] = "failed"  # lint is not required
        self.assertEqual(decide(packet), "clear")

    def test_rotation_balances_methods_variants_and_halves(self):
        seen = Counter()
        for seed in range(4, 8):
            trials = assignments(seed)
            self.assertEqual(trials, assignments(seed))
            for half, part in enumerate((trials[:8], trials[8:])):
                self.assertEqual(Counter(t[0] for t in part), dict.fromkeys(METHODS, 4))
                self.assertEqual({t[2] for t in part}, {f for f, _ in FAMILIES})
                seen.update((t[2], t[0], t[1], half) for t in part)
        self.assertEqual(len(seen), 64)
        self.assertEqual(set(seen.values()), {1})
        for seed in (-1, True, "4"):
            with self.assertRaises(ValueError):
                assignments(seed)

    def test_block_summary_recomputes_and_does_not_drop_incomplete_sessions(self):
        sessions = [run(script(seed), seed)[0] for seed in range(4, 8)]
        sessions[0]["summary"] = {}
        self.assertEqual(summarize(sessions)["median_assisted_minus_plain_seconds"], 0)
        self.assertEqual(summarize(sessions[:-1])["missing_seeds"], [7])
        with self.assertRaises(ValueError):
            summarize(sessions + [sessions[0]])
        sessions[0] = run(["quit"], 4)[0]
        self.assertIsNone(summarize(sessions)["median_assisted_minus_plain_seconds"])
        sessions[0]["trials"][0]["truth"] = "not a finding"
        with self.assertRaises(ValueError):
            summarize(sessions)

    def test_scripted_complete_session(self):
        result, _ = run(script(setup="5 20"))
        self.assertEqual({r["outcome"] for r in result["trials"]}, {"answered"})
        self.assertEqual(result["setup_minutes"], {"plain": 5, "assisted": 20})
        self.assertEqual(
            result["summary"]["assisted_minus_plain"],
            {
                "all_cases_correct_after_rework": True,
                "guardrail_held": True,
                "seconds": 0,
                "seconds_including_setup": 900,
                "break_even_cases_at_this_pace": None,
            },
        )

    def test_wrong_answer_is_returned_and_charged(self):
        trials = assignments(42)
        n = next(i for i, t in enumerate(trials) if t[0] == "assisted" and t[-1] == "unknown")
        result, _ = run(script(change={n: "clear"}) + ["", "evidence", "unknown"])
        row = result["trials"][n]
        self.assertEqual((row["answer"], row["rework"]), ("clear", "resolved"))
        summary = result["summary"]
        self.assertEqual(summary["assisted"]["wrong_clear"], 1)
        self.assertEqual(summary["assisted"]["rework_seconds"], 1)
        difference = summary["assisted_minus_plain"]
        self.assertEqual(difference["seconds"], 1)
        self.assertFalse(difference["guardrail_held"])
        self.assertIsNone(difference["seconds_including_setup"])

    def test_abandoned_and_unreached_cases_stay_in_report(self):
        result, _ = run(["", "", "skip", "", "nonsense", "quit"])
        rows = result["trials"]
        self.assertEqual(len(rows), 16)
        self.assertEqual(Counter(r["outcome"] for r in rows), {"abandoned": 2, "not_reached": 14})
        self.assertEqual([r["seconds"] for r in rows[:3]], [1, 1, None])
        summary = result["summary"]
        self.assertEqual(sum(summary[m]["assigned"] for m in METHODS), 16)
        self.assertIsNone(summary["assisted_minus_plain"]["seconds"])
        self.assertIsNone(summary["assisted_minus_plain"]["guardrail_held"])

        n = next(i for i, t in enumerate(assignments(42)) if t[-1] != "clear")
        result, _ = run(script(change={n: "clear"}))  # input ends before the returned case
        self.assertEqual(result["trials"][n]["rework"], "not_reached")
        self.assertIsNone(result["summary"]["assisted_minus_plain"]["seconds"])

    def test_break_even_arithmetic(self):
        rows = [
            {
                "method": m,
                "outcome": "answered",
                "answer": "clear",
                "truth": "clear",
                "seconds": s,
                "rework": "none",
                "rework_seconds": None,
            }
            for m, s in (("plain", 30), ("assisted", 20))
        ]
        difference = score(rows, {"plain": 0, "assisted": 1})["assisted_minus_plain"]
        self.assertEqual(difference["seconds"], -10)
        self.assertEqual(difference["seconds_including_setup"], 50)
        self.assertEqual(difference["break_even_cases_at_this_pace"], 6)


if __name__ == "__main__":
    unittest.main()
