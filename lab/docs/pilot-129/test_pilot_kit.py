"""python -B -m unittest discover -s docs/pilot-129"""

from collections import Counter
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
import csv
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]

from engineering.shadow import evaluate, load, packet  # noqa: E402
from review_plan import SHEET, main, plan, read  # noqa: E402

PAGE = (HERE / "Pilot-Brief.html").read_text("utf-8")
SMOKE = """
const [page, library] = process.argv.slice(1);
const {readFileSync} = await import('node:fs');
const {Window} = await import(library);
const html = readFileSync(page, 'utf8');
const window = new Window();
const {document} = window;
document.write(html.replace(/<script>[^]*<\\/script>/, '').replace(/<style>[^]*?<\\/style>/g, ''));
const source = html.match(/<script>([^]*)<\\/script>/)[1];
const names = ['document', 'window', 'HTMLElement', 'HTMLInputElement', 'HTMLSelectElement',
  'HTMLButtonElement', 'HTMLFormElement', 'HTMLTableElement', 'HTMLTableSectionElement'];
const {cost, breakEven, cheapest} = new Function(...names,
  source + '; return {cost, breakEven, cheapest};')(...names.map(n => n === 'window' ? window : window[n] ?? document));
const text = id => document.getElementById(id).textContent;
const set = (id, value) => {
  document.getElementById(id).value = value;
  document.getElementById('form').dispatchEvent(new window.Event('input'));
};
const out = {blank: [text('verdict'), text('note')]};
document.getElementById('example').click();
out.example = [text('verdict'), text('note'), text('breakeven'), text('basis')];
out.totals = [...document.querySelectorAll('#costs tr:last-child td')].map(cell => cell.textContent);
set('vitryc-minutes', '7.25');
out.tie = [text('verdict'), text('note')];
set('vitryc-setup', '900');
out.never = text('breakeven');
set('volume', '0');
out.zero = [text('verdict'), document.getElementById('breakdown').hidden];
document.getElementById('clear').click();
out.cleared = [text('verdict'), document.getElementById('volume').value, text('basis')];
const boxes = [...document.querySelectorAll('#questions input')];
for (const box of boxes) box.checked = true;
document.getElementById('questions').dispatchEvent(new window.Event('change'));
out.fit = text('fitStatus');
const free = {minutes: 0, setup: 0, upkeep: 0, other: 0};
const costs = {today: cost(10, 30, 2, {...free, minutes: 6}), query: cost(10, 30, 2, {...free, other: 40}),
  vitryc: cost(10, 30, 2, {minutes: 2, setup: 1, upkeep: 0.5, other: 5})};
out.hand = [costs, cheapest(costs), breakEven(10, 30, 2, costs)];
console.log(JSON.stringify(out));
"""


def write(path: Path, header: tuple[str, ...], rows: Sequence[tuple[object, ...]]) -> None:
    with path.open("w", newline="") as file:
        csv.writer(file).writerows([header, *rows])


def run(*args: object) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = main([str(a) for a in args])
    return code, out.getvalue()


class PlannerTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.export = self.root / "export"
        self.export.mkdir()
        self.cases = self.export / "cases.csv"
        self.sheet = self.root / "sheet.csv"
        self.write_cases([(f"c{n}", f"o{n}", f"r{n}", 200) for n in range(30)])

    def write_cases(self, rows: Sequence[tuple[object, ...]]) -> None:
        write(self.cases, ("case_id", "order_id", "refund_id", "known_at"), rows)

    def plan(self) -> tuple[int, str]:
        return run("plan", self.cases, "--reviewers", "p1", "p2", "--seed", 7, "--out", self.sheet)

    def complete(self) -> list[dict[str, str]]:
        """Invented answers: every third case is a violation and Vitryc takes half the time."""
        rows = read(self.sheet, SHEET)
        for row in rows:
            row["label"] = "clear" if int(row["case_id"][1:]) % 3 else "violation"
            row["active_seconds"] = "100" if row["arm"] == "baseline" else "50"
        return rows

    def save(self, rows: list[dict[str, str]]) -> None:
        write(self.sheet, SHEET, [tuple(row.values()) for row in rows])

    def test_assignment_is_balanced_and_ignores_export_order(self) -> None:
        for size in (30, 32, 34):
            ids = [f"c{n}" for n in range(size)]
            tasks = plan(ids, ("p1", "p2"), 7)
            self.assertEqual(tasks, plan(ids[::-1], ("p1", "p2"), 7))
            self.assertNotEqual(tasks, plan(ids, ("p1", "p2"), 8))
            for reviewer in ("p1", "p2"):
                mine = [t for t in tasks if t.reviewer == reviewer]
                self.assertEqual({t.case_id for t in mine}, set(ids))
                self.assertEqual(
                    Counter(t.arm for t in mine), {"baseline": size // 2, "vitryc": size // 2}
                )
            first = Counter(t.arm for t in tasks if t.position == 1)
            self.assertEqual(first, {"baseline": size // 2, "vitryc": size // 2})

    def test_completed_sheet_scores_in_the_shadow_tool(self) -> None:
        self.assertEqual(self.plan()[0], 0)
        manifest = {
            "schema": "vitryc-shadow-v1",
            "evidence": "synthetic",
            "sampling": "constructed",
            "registered_cases": 30,
            "nonce": "0" * 32,
            "policy": {"currency": "USD", "action_cap_cents": 50, "order_cap_cents": 50},
            "authorization": None,
        }
        (self.export / "manifest.json").write_text(json.dumps(manifest))
        write(
            self.export / "refunds.csv",
            tuple(
                "order_id refund_id amount_cents currency issued_at outcome approval seen_at".split()
            ),
            [
                (f"o{n}", f"r{n}", 40 if n % 3 else 60, "USD", 100, "success", "no", 110)
                for n in range(30)
            ],
        )
        write(
            self.export / "coverage.csv",
            ("order_id", "complete_through", "seen_at"),
            [(f"o{n}", 150, 160) for n in range(30)],
        )
        write(
            self.export / "adjudications.csv",
            ("case_id", "role", "label", "blinded"),
            [
                (f"c{n}", role, "clear" if n % 3 else "violation", "yes")
                for n in range(30)
                for role in ("reviewer_a", "reviewer_b")
            ],
        )
        # Rehearse the operator sequence; the seconds are invented, not measured.
        rows = self.complete()
        for index, row in enumerate(rows):
            if row["arm"] == "vitryc":
                path = self.root / f"slot-{index}.json"
                args = [str(self.export), "--case", row["case_id"], "--out", str(path)]
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(packet.main(args), 0)
                last = json.loads(path.read_bytes())["frames"][-1]
                self.assertEqual((last["known"], last["status"]), (200, row["label"]))
        self.save(rows)
        reviews = self.export / "reviews.csv"
        code, message = run("collect", self.sheet, "--cases", self.cases, "--out", reviews)
        self.assertEqual(code, 0, message)
        self.assertEqual(reviews.stat().st_mode & 0o777, 0o600)
        report = evaluate(load(self.export)).aggregate
        timing = report["review_timing"]
        self.assertEqual(
            (timing["completed_pairs"], timing["same_reviewer_pairs"], timing["baseline_first"]),
            (30, 0, 15),
        )
        self.assertTrue(report["gates"]["advantage_over_sql_measured"])
        self.assertEqual(report["decision"], "hold")  # Invented records can never pass.

    def test_unfair_or_unfinished_input_is_refused_without_repeating_it(self) -> None:
        self.assertEqual(self.plan()[0], 0)
        self.assertEqual(self.plan()[0], 2)  # Never replaces a sheet.
        good = self.complete()
        collect = ("collect", self.sheet, "--cases", self.cases, "--out", self.root / "out.csv")
        for change in ({"label": ""}, {"active_seconds": "0"}, {"case_id": "secret"}, {"arm": "x"}):
            self.save([{**good[0], **change}, *good[1:]])
            code, message = run(*collect)
            self.assertEqual(code, 2, change)
            self.assertNotIn("secret", message)
        self.save(good[1:])
        self.assertEqual(run(*collect)[0], 2)

        self.sheet = self.root / "other.csv"
        for rows in (
            [(f"c{n}", f"o{n}", "r", 1) for n in range(29)],
            [(f"c{n}", f"o{n}", "r", 1) for n in range(31)],
            [(f"c{n}", "same-order", f"r{n}", 1) for n in range(30)],
        ):
            self.write_cases(rows)
            self.assertEqual(self.plan()[0], 2)
        self.assertFalse(self.sheet.exists())

    def test_private_output_is_refused_inside_a_repository(self) -> None:
        (self.root / ".git").mkdir()
        self.assertEqual(self.plan()[0], 2)
        self.assertFalse(self.sheet.exists())


class BriefTest(unittest.TestCase):
    def test_page_is_self_contained(self) -> None:
        self.assertIn("default-src 'none'", PAGE)
        self.assertEqual(PAGE.count("url(data:font/woff2;base64,"), 3)
        self.assertNotRegex(PAGE, r"""(?:src|href)=["']?(?!#)|url\((?!data:|#)|@import""")
        self.assertNotRegex(PAGE, r"\b(?:fetch|XMLHttpRequest|WebSocket|localStorage|sendBeacon)\b")

    def test_quoted_results_match_the_saved_report(self) -> None:
        report = json.loads((ROOT / "reports/shadow-126/aggregate.json").read_text())
        coverage, arms = report["coverage"], report["arms"]
        self.assertEqual(report["vitryc_vs_sql"]["same_finding"], 60)
        self.assertEqual(coverage["refund_not_in_export"] + coverage["contradictory_order"], 6)
        for arm in arms.values():
            self.assertEqual(arm["missed_violations"]["count"], 3)
            self.assertEqual(arm["false_flags"]["count"], 3)
        for claim in ("all 60 invented cases", "Six more were withheld", "missed three violations"):
            self.assertIn(claim, PAGE)

        self.assertIn("Studio opened all 60 eligible packets", PAGE)
        self.assertIn("No one has been timed using it on real work", PAGE)

    def test_calculator_and_questions(self) -> None:
        node, modules = shutil.which("node"), os.environ.get("HAPPY_DOM_MODULES")
        if not node or not modules:
            self.skipTest("set HAPPY_DOM_MODULES to a node_modules folder containing happy-dom")
        library = (Path(modules) / "happy-dom/lib/index.js").resolve().as_uri()
        page = str(HERE / "Pilot-Brief.html")
        done = subprocess.run(
            [node, "--input-type=module", "-e", SMOKE, page, library],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["blank"][0], "Enter your figures")
        self.assertIn("14 of 14", out["blank"][1])
        self.assertEqual(out["totals"], ["$16,800", "$12,000", "$12,900"])
        self.assertEqual(out["example"][0], "The query costs least")
        self.assertIn("$900 more", out["example"][1])
        self.assertIn("invented", out["example"][3])
        self.assertIn("tie", out["tie"][0])
        self.assertIn("cannot break even", out["never"])
        self.assertEqual(out["zero"], ["Check your figures", True])
        self.assertEqual(out["cleared"], ["Enter your figures", "", ""])
        self.assertTrue(re.match(r"8 of 8 confirmed\. Next, agree written", out["fit"]))
        # By hand: 20 cases at $0.50 a minute. Today 60; query 80; Vitryc 20 + 30 + 30 + 10.
        costs, cheapest, minutes = out["hand"]
        self.assertEqual([costs[n]["total"] for n in ("today", "query", "vitryc")], [60, 80, 90])
        self.assertEqual((cheapest, minutes), (["today"], -1))


if __name__ == "__main__":
    unittest.main()
