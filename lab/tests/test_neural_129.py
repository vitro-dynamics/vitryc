"""Controls for dependency gold, prefix-only warnings and study 129 replay."""

from collections import Counter, defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools.model_checks.check_neural_129 import audit, bootstrap, counts, observe, rank, replay
from tools.model_checks.neural_129 import ROOT, Case, blocked, panel, questions, verify


class Neural129(TestCase):
    def test_branch_is_not_prerequisite_of_sibling(self) -> None:
        graph = {"root": [], "a": ["root"], "b": ["root"], "join": ["a", "b"]}
        edges = {r.id: r.relation for r in questions("repo", graph)}
        self.assertEqual(len(edges), 12)
        self.assertEqual(edges["repo/root/join"], "indirect")
        self.assertEqual(edges["repo/a/join"], "direct")
        self.assertEqual(edges["repo/a/b"], "absent")
        self.assertEqual(edges["repo/join/root"], "absent")
        self.assertEqual(blocked(graph, "a"), {"join"})
        with self.assertRaises(ValueError):
            list(questions("repo", {"a": ["b"], "b": ["a"]}))

    def test_panel_controls(self) -> None:
        cases = panel()
        verify(cases)
        self.assertEqual(len({c.text for c in cases}), 200)
        self.assertEqual(len({c.repo for c in cases}), 12)
        self.assertEqual(Counter(c.gold for c in cases), {"A": 100, "B": 100})
        oracle = [observe(c, [1, 1, 1], 1 if c.gold == "A" else -1) for c in cases]
        self.assertEqual(counts(oracle)["errors"], 0)
        self.assertEqual(counts([observe(c, [1, 1, 1], 0) for c in cases])["ties"], 200)
        constant = [observe(c, [1, 1, 1], 1) for c in cases]
        self.assertEqual(counts(constant)["false_support"], 100)
        self.assertEqual(rank(constant, "9"), {"auc": 0.5, "recall": 0.25, "lift": 1.0})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            verify(cases + cases[:1])

    def test_prefix_scores_ignore_future_and_gold(self) -> None:
        yes = Case("org/repo/one", "fixed", "direct", False)
        no = Case("org/repo/two", "fixed", "absent", False)
        a = observe(yes, [2, -2, -2], 1)
        b = observe(no, [2, -2, 0], -4)
        self.assertEqual(a.scores["9"], b.scores["9"])
        self.assertEqual(a.scores["18"], b.scores["18"])
        self.assertAlmostEqual(a.scores["18"], a.scores["9"] + 0.5)
        self.assertAlmostEqual(a.scores["27"], a.scores["9"] + 1 / 3)
        self.assertAlmostEqual(b.scores["27"], 0.5 + 2 / 3)

    def test_bootstrap_keeps_repositories_of_one_owner_together(self) -> None:
        rows = [
            observe(Case("org/x/a", "a", "direct", False), [3, 3, 3], 1),
            observe(Case("org/y/b", "b", "absent", False), [0, 0, 0], 1),
        ]
        result = bootstrap(rows)
        self.assertEqual(result["owners"], ["org"])
        self.assertEqual(result["invalid"], 0)
        self.assertEqual(result["auc_95"]["9"], [1, 1])
        self.assertEqual(result["lower_gains"]["9"], {"cheap": 0.5, "final": 0.5})
        one_class = bootstrap(rows[:1])
        self.assertEqual(one_class["invalid"], one_class["draws"])

    def test_reported_answer_separation_is_not_error_separation(self) -> None:
        # Descriptive check of the archived run, not a threshold for future runs.
        path = ROOT / "run.jsonl"
        rows, _ = replay(path)
        prefixes: dict[str, str] = defaultdict(str)
        for event in map(json.loads, path.read_text().splitlines()):
            if event["kind"] == "early":
                self.assertNotEqual(event["margin"], 0)
                prefixes[event["id"]] += "A" if event["margin"] > 0 else "B"
        self.assertEqual(
            Counter((prefixes[r.case.id], r.answer) for r in rows),
            {("AAA", "A"): 137, ("AAA", "B"): 5, ("AAB", "B"): 58},
        )
        self.assertLess(
            max(r.scores["27"] for r in rows if r.answer == "A"),
            min(r.scores["27"] for r in rows if r.answer == "B"),
        )
        top = sorted(rows, key=lambda r: -r.scores["27"])[:50]
        self.assertEqual(counts(top)["false_support"], 0)
        self.assertEqual(counts(top)["false_reject"], 4)

    def test_archive_and_corruptions(self) -> None:
        audit()
        raw = (ROOT / "run.jsonl").read_bytes()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "run.jsonl"
            for bad in (
                raw.replace(b'"completed": 9', b'"completed": 18', 1),
                raw.replace(b'"repetition": 1', b'"repetition": true', 1),
                raw.rsplit(b"\n", 2)[0],
                raw + b"{}\n",
            ):
                self.assertNotEqual(raw, bad)
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    replay(path)
