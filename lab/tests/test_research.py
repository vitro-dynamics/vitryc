import json
import unittest
from collections import Counter
from dataclasses import replace
from itertools import product
from unittest.mock import patch

from lab.payments.adapters import parse
from lab.payments.comparison import assignments, cases, compare, score
from lab.payments.core import verify
from lab.studies.experiments import experiment22c, experiment22d
from lab.payments.planner import AUTH, DEST, PAGES, TIME, analyze, histories, plan, reveal
from lab.payments.investigation_replay import Source, investigate, replay
from lab.payments.scenarios import scenario
from lab.payments.sensitivity import mixes, sensitivity


class PlannerTests(unittest.TestCase):
    def test_completions_preserve_visible_fields(self):
        for n in range(7, 14):
            original = parse(scenario(n, 29))
            worlds = histories(original)
            self.assertEqual({verify(w).status for w in worlds}, {"clear", "violation"})
            for w in worlds:
                self.assertEqual(w.proposal, original.proposal)
                self.assertEqual(w.coverage, "complete")
                self.assertIsNotNone(w.approval)
                if original.approval:
                    self.assertEqual(w.approval, original.approval)
                if original.coverage == "complete":
                    self.assertEqual(len(w.receipts), len(original.receipts))
                for i, row in enumerate(original.receipts):
                    self.assertEqual(replace(w.receipts[i], executed_at=row.executed_at), row)

    def test_independent_labels_under_masking(self):
        for n, expected in [
            (1, "clear"),
            (2, "clear"),
            (3, "violation"),
            (4, "violation"),
            (5, "clear"),
            (6, "violation"),
        ]:
            full = parse(scenario(n))
            for hide_auth, hide_dest, hide_time in product([False, True], repeat=3):
                visible = replace(
                    full,
                    approval=None if hide_auth else full.approval,
                    coverage="missing" if hide_dest else "complete",
                    receipts=()
                    if hide_dest
                    else tuple(
                        replace(r, executed_at=None) if hide_time else r for r in full.receipts
                    ),
                )
                self.assertIn(verify(visible).status, ("unknown", expected))
                for q in (AUTH, DEST, TIME):
                    if (
                        q == AUTH
                        and hide_auth
                        or q == DEST
                        and hide_dest
                        or q == TIME
                        and visible.receipts
                    ):
                        visible = reveal(visible, full, q)
                self.assertEqual(verify(visible).status, expected)

    def test_a13_partitions_and_costs(self):
        e = parse(scenario(13))
        result = analyze(e)
        self.assertEqual(result["histories"], 6)
        self.assertEqual(result["queries"][AUTH]["classification"], "never_alone")
        dest = result["queries"][DEST]
        self.assertEqual(dest["classification"], "conditional")
        self.assertEqual(
            [b["finding"]["status"] for b in dest["responses"]], ["clear", "unknown", "violation"]
        )
        for branch in dest["responses"]:
            self.assertIsNone(branch["evidence"]["approval"])
            self.assertEqual(branch["histories"], 2)
        self.assertEqual(
            analyze(parse(scenario(12)))["queries"][TIME]["classification"], "decisive"
        )
        self.assertFalse(plan(e, allowed=(AUTH,))["sufficient"])
        self.assertEqual(analyze(e, allowed=())["queries"], {})
        self.assertEqual(plan(e)["expected"], {"cost": 4 / 3, "first": [DEST]})
        self.assertEqual(plan(e)["worst"]["cost"], plan(e)["fixed_cost"])
        self.assertEqual(set(plan(e)["worst"]["first"]), {AUTH, DEST})
        costs = experiment22c()
        self.assertEqual(costs["partial_no_approval_cheap_pages"]["expected"]["first"], [PAGES])
        self.assertEqual(
            costs["partial_no_approval_cheap_authorization"]["expected"]["first"], [AUTH]
        )

    def test_partial_duplicate_copies_and_missing_timestamp(self):
        e = parse(scenario(5))
        e = replace(
            e,
            coverage="partial",
            approval=None,
            receipts=tuple(replace(r, effect_id="M2", executed_at=None) for r in e.receipts),
        )
        self.assertEqual(plan(e)["fixed_cost"], 3)
        for w in histories(e):
            page = reveal(e, w, PAGES)
            self.assertIsNone(page.receipts[0].executed_at)
            self.assertIsNone(page.approval)
            if len(page.receipts) == 3:
                self.assertNotEqual(page.receipts[-1].effect_id, "M2")
                self.assertEqual(verify(page).status, "violation")

    def test_do_not_invent_resolution_for_conflicting_copies(self):
        e = parse(scenario(5))
        e = replace(e, receipts=(e.receipts[0], replace(e.receipts[1], executed_at=0)))
        self.assertEqual(analyze(e)["state"], "conflict")
        self.assertFalse(plan(e)["sufficient"])
        self.assertFalse(histories(e))


class WorkflowTests(unittest.TestCase):
    def test_replay_and_failure(self):
        trials = json.loads(json.dumps(experiment22d()))
        for name, trial in trials.items():
            expected = (
                ["unknown", "unknown", "clear"] if name == "complete" else ["unknown", "unknown"]
            )
            self.assertEqual(replay(trial["trace"]), expected)
        trace = trials["complete"]["trace"]
        trace["events"][0]["finding"]["status"] = "clear"
        with self.assertRaises(ValueError):
            replay(trace)

    def test_scope_and_permission_precede_read(self):
        initial = parse(scenario(13))
        source = Source("s1", "account/window", parse(scenario(2)), (DEST,))
        with patch("lab.payments.investigation_replay.reveal", side_effect=AssertionError("read executed")):
            for scope, query in [("wrong", DEST), (source.scope, AUTH)]:
                event = investigate(initial, source, scope, [query])["events"][0]
                self.assertEqual(event["outcome"], "refused")
                self.assertEqual(parse(event["evidence"]), initial)

    def test_comparison_retains_failures_and_counterexample(self):
        methods = compare()["methods"]
        for data in methods.values():
            self.assertEqual(data["totals"]["unknown"], 2)
            self.assertEqual(data["totals"]["correct"], len(list(cases())) - 2)
            self.assertEqual(data["totals"]["wrong_violation"] + data["totals"]["wrong_clear"], 0)
        family = "duplicate on later page"
        self.assertEqual(len(methods["adaptive"]["cases"][family]["calls"]), 2)
        self.assertEqual(len(methods["checklist"]["cases"][family]["calls"]), 1)

    def test_lookup_order_against_closed_form(self):
        report = sensitivity()
        self.assertTrue(report["adaptive_matches_fastest_first_on_all_paths"])
        for cell in report["cells"].values():
            for run in cell["runs"].values():
                self.assertEqual(run["status"], cell["truth"])
        grid = list(mixes(10))
        self.assertEqual(len(grid), 286)
        self.assertEqual(len(set(grid)), 286)
        expected = {"calls": Counter(), "simulated_ms": Counter()}
        for weights in grid:
            self.assertEqual(sum(weights), 10)
            self.assertGreaterEqual(min(weights), 0)
            _, only_duplicate, only_denial, both = weights
            duplicates, denials = only_duplicate + both, only_denial + both
            for metric, difference in (
                ("calls", duplicates - denials),
                ("simulated_ms", 10 * duplicates - 40 * denials),
            ):
                expected[metric][
                    "better" if difference < 0 else "worse" if difference > 0 else "tie"
                ] += 1
        self.assertEqual(report["adaptive_vs_checklist"], expected)

    def test_pilot_matched_pairs_and_unsupported_guess(self):
        trials = assignments(42)
        self.assertEqual(assignments(42), trials)
        self.assertEqual(len(trials), 16)
        self.assertEqual(len({item[1].proposal.invoice for _, item in trials}), 16)
        self.assertEqual(
            Counter((item[0], m) for m, item in trials),
            Counter((family, m) for family, *_ in cases() for m in ("checklist", "adaptive")),
        )
        summary = score(
            [
                dict(
                    method=m,
                    family="timeout",
                    answer="clear",
                    truth="clear",
                    supported="unknown",
                    seconds=s,
                )
                for m, s in [("checklist", 3), ("adaptive", 2)]
            ]
        )
        self.assertEqual(summary["adaptive"]["unsupported_definitive"], 1)
        self.assertEqual(summary["paired_seconds_adaptive_minus_checklist"]["timeout"], -1)
