"""python -B -m unittest engineering.shadow.test_shadow"""

from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import date
import io
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from typing import Any, Optional
import unittest
from unittest.mock import patch

from engineering.shadow import engines, synthetic
from engineering.shadow.__main__ import main
from engineering.shadow.intake import Case, Coverage, Export, IntakeError, Policy, Refund, load
from engineering.shadow.score import evaluate

ROOT = Path(__file__).resolve().parents[2]
SAVED = ROOT / "reports/shadow-126"
WRONG_SOURCE = {
    "store credit missing from a history marked complete",
    "approval given by email but exported as no",
    "reviewers never settled it",
    "two exports disagree about the amount",
    "refund absent from the export",
}


def cli(*args: object) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def random_export(orders: int) -> Export:
    """Small clocks and amounts make boundaries, ties and late corrections common."""
    rng = random.Random(126)
    refunds: dict[tuple[str, str, int], Refund] = {}
    coverage: dict[tuple[str, int], Coverage] = {}
    cases = []
    for n in range(orders):
        order = f"o{n}"
        for name in "abc"[: rng.randint(1, 3)]:
            issued = rng.randint(1, 4)
            for _ in range(rng.randint(1, 3)):
                seen = issued + rng.randint(0, 5)
                refunds[order, name, seen] = Refund(
                    order,
                    f"{order}-{name}",
                    rng.randint(0, 7),
                    rng.choice(("USD",) * 6 + ("CAD", None)),
                    issued,
                    rng.choice(("success",) * 5 + ("failure", None)),
                    rng.choice(("yes", "no", "no", None)),
                    seen,
                )
        for _ in range(rng.randint(0, 2)):
            seen = rng.randint(1, 8)
            through = rng.choice((None, 2, 4, 9, 9, 9))
            coverage[order, seen] = Coverage(order, through, seen)
        cases.append(Case(f"c{n}", order, f"{order}-a", rng.randint(1, 10)))
    return Export(
        "synthetic",
        "constructed",
        Policy("USD", 6, 8),
        tuple(refunds.values()),
        tuple(coverage.values()),
        tuple(cases),
        {},
        None,
        frozenset(),
        0,
        "",
    )


class ShadowTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.export = self.root / "export"
        synthetic.write(self.export)

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.export / name
        text = path.read_text("utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), "utf-8")

    def manifest(self, **changes: Any) -> None:
        path = self.export / "manifest.json"
        path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), **changes}), "utf-8")

    def reviews(self, rows: list[tuple[object, ...]]) -> None:
        with (self.export / "reviews.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("case_id", "arm", "reviewer", "position", "active_seconds", "label"))
            writer.writerows(rows)

    def rejected(self, contains: str, *, today: Optional[date] = None) -> None:
        with self.assertRaises(IntakeError) as caught:
            load(self.export, today=today)
        self.assertIn(contains, str(caught.exception))

    def test_both_routes_match_hand_labels_when_source_data_is_right(self) -> None:
        results = iter(evaluate(load(self.export)).cases)
        for _ in range(synthetic.REPEATS):
            for name, scenario in synthetic.SCENARIOS.items():
                for case in scenario.cases:
                    got = next(results)
                    if name not in WRONG_SOURCE:
                        self.assertEqual((got.vitryc, got.sql), (case.label, case.label), name)

    def test_routes_agree_on_random_histories_and_the_check_can_fail(self) -> None:
        export = random_export(3000)
        ours = engines.vitryc_findings(export, list(export.cases))
        self.assertEqual(ours, engines.sql_findings(export, list(export.cases)))
        self.assertEqual(set(ours.values()), {"clear", "violation", "unknown"})
        for old, new in (
            ("r.seen_at <= c.known_at", "r.seen_at <= c.known_at + 1"),
            ("ORDER BY r.seen_at DESC", "ORDER BY r.seen_at"),
            ("OR o.issued_at = t.issued_at", ""),
            ("a.complete_through >= t.issued_at", "a.complete_through > t.issued_at"),
            ("> :order_cap", ">= :order_cap"),
        ):
            self.assertIn(old, engines.QUERY)
            with patch.object(engines, "QUERY", engines.QUERY.replace(old, new)):
                self.assertNotEqual(ours, engines.sql_findings(export, list(export.cases)), old)

    def test_saved_evidence_reproduces(self) -> None:
        for path in self.export.iterdir():
            saved = SAVED / "synthetic-export" / path.name
            self.assertEqual(path.read_bytes(), saved.read_bytes(), path.name)
        saved_report = json.loads((SAVED / "aggregate.json").read_text("utf-8"))
        current = evaluate(load(self.export)).aggregate
        # Code edits change the method digest; only changed results should fail here.
        self.assertEqual({**saved_report, "method_sha256": current["method_sha256"]}, current)
        fresh = self.root / "aggregate.json"
        cli("run", self.export, "--out", fresh)
        code, out, _ = cli("verify", self.export, fresh)
        self.assertEqual((code, json.loads(out)), (0, {"reproduced": True, "different": []}))
        self.edit("adjudications.csv", "case-001,reviewer_a,clear", "case-001,reviewer_a,unknown")
        code, out, _ = cli("verify", self.export, SAVED / "aggregate.json")
        self.assertEqual(code, 1)
        self.assertIn("input_sha256", json.loads(out)["different"])

    def test_misses_false_flags_and_dropped_cases_stay_in_the_counts(self) -> None:
        report = evaluate(load(self.export)).aggregate
        for arm in report["arms"].values():
            self.assertEqual(arm["missed_violations"]["count"], 3)
            self.assertEqual(arm["false_flags"]["count"], 3)
            self.assertEqual(arm["decided"]["of"], 66)
        self.assertEqual(report["coverage"]["contradictory_order"], 3)
        self.assertEqual(report["coverage"]["refund_not_in_export"], 3)
        self.assertEqual(report["adjudication"]["unresolved"], 3)
        self.assertEqual(report["review_timing"], {"status": "not_supplied"})
        self.assertEqual(report["decision"], "hold")

    def test_intake_rejects_without_repeating_values(self) -> None:
        self.edit("refunds.csv", "order-001,", "jane@example.org,")
        self.rejected("refunds.csv line 2: order_id")
        code, out, err = cli("run", self.export)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("jane", err)

    def test_intake_rejects_extra_columns_lost_cases_and_misnamed_files(self) -> None:
        (self.export / "review.csv").write_text("x")
        self.rejected("not in the intake contract")
        (self.export / "review.csv").unlink()
        self.manifest(registered_cases=67)
        self.rejected("keep every registered case")
        self.manifest(registered_cases=66)
        self.edit("refunds.csv", "seen_at", "seen_at,email")
        self.rejected("header must be exactly")

    def test_authorization_is_required_current_and_outside_git(self) -> None:
        self.manifest(evidence="authorized_export")
        self.rejected("authorization: expected exactly")
        grant = dict(reference="agreement-1", purpose="offline_shadow_evaluation")
        self.manifest(authorization={**grant, "expires_on": "2027-01-31"})
        self.rejected("expired", today=date(2027, 2, 1))
        load(self.export, today=date(2027, 1, 31))
        self.manifest(authorization={**grant, "expires_on": "9999-12-31"})
        (self.root / ".git").mkdir()
        code, _, err = cli("run", self.export)
        self.assertEqual(code, 2)
        self.assertIn("outside the Git repository", err)

    def test_timing_uses_completed_pairs_only(self) -> None:
        def pair(n: int, baseline: int, assisted: int) -> list[tuple[object, ...]]:
            first = 1 + n % 2
            return [
                (f"case-{n:03}", "baseline", "p1", first, baseline, "clear"),
                (f"case-{n:03}", "vitryc", "p2", 3 - first, assisted, "clear"),
            ]

        rows = [row for n in range(1, 5) for row in pair(n, 100 + n, 60)]
        self.reviews(rows)
        timing = evaluate(load(self.export)).aggregate["review_timing"]
        self.assertIsNone(timing["seconds"])
        self.reviews([*rows, *pair(5, 200, 90), ("case-006", "baseline", "p1", 1, 9, "abandoned")])
        timing = evaluate(load(self.export)).aggregate["review_timing"]
        self.assertEqual((timing["completed_pairs"], timing["abandoned_reviews"]), (5, 1))
        self.assertEqual(
            timing["seconds"],
            {"baseline_median": 103, "vitryc_median": 60, "median_paired_difference": -43},
        )

    def test_outputs_are_private_new_and_outside_the_source(self) -> None:
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.export.iterdir()}
        out, private = self.root / "aggregate.json", self.root / "cases.json"
        self.assertEqual(cli("run", self.export, "--out", self.export / "x.json")[0], 2)
        repo = self.root / "repo"
        (repo / ".git").mkdir(parents=True)
        self.assertEqual(cli("run", self.export, "--private-cases", repo / "x.json")[0], 2)
        self.assertFalse((repo / "x.json").exists())
        self.assertEqual(cli("run", self.export, "--out", out, "--private-cases", private)[0], 0)
        self.assertEqual(cli("run", self.export, "--out", out)[0], 2)
        self.assertEqual({p.stat().st_mode & 0o777 for p in (out, private)}, {0o600})
        self.assertNotRegex(out.read_text(), r"case-\d|order-\d")
        self.assertIn("case-001", private.read_text())
        after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.export.iterdir()}
        self.assertEqual(before, after)

    def test_run_opens_no_socket_process_or_file_for_writing(self) -> None:
        script = """
import os, runpy, sys
def guard(event, args):
    writing = event == "open" and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR)
    if writing or event.startswith(("socket.", "subprocess.", "os.exec", "os.posix_spawn")):
        os.write(2, event.encode())
        os._exit(99)
sys.addaudithook(guard)
sys.argv = ["shadow", "run", sys.argv[1]]
runpy.run_module("engineering.shadow", run_name="__main__")
"""
        done = subprocess.run(
            [sys.executable, "-B", "-c", script, str(self.export)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(json.loads(done.stdout)["evidence"], "synthetic")


if __name__ == "__main__":
    unittest.main()
