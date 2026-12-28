"""Claim selection, scope, and safety gates on paired examples, without model weights."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.review.report_scope import CONTRACT, STARTER, intake
from tools.model_checks.scope import select
from tools.model_checks.scope_cases import AXES, DOMAINS, roster
from vitryc import Vitryc


class ScopeChecks(unittest.TestCase):
    def test_request_cannot_be_replaced_by_report(self):
        with TemporaryDirectory() as tmp:
            client = Vitryc.init(Path(tmp) / "p", use_case=STARTER)
            request = dict(
                customer="c", account="a", document="d", date="2026-12-16", unit="kg", revision=7
            )
            report = dict(
                request,
                lifecycle="current",
                sources="consistent",
                coverage="complete",
                requested_revision=6,
                required_state="superseded",
            )

            def check():
                return client.gate(
                    intake(request, report, "run"),
                    pin=client.contract_pin(CONTRACT),
                    run="run",
                    at=10,
                    known=12,
                    contract=CONTRACT,
                )

            self.assertTrue(check()["passed"])
            report["revision"] = 6
            self.assertEqual(check()["status"], "violation")
            del report["revision"]
            self.assertEqual(check()["status"], "unknown")
            report["lifecycle"] = "superseded"
            self.assertEqual(check()["status"], "violation")
            report["revision"] = "7"
            with self.assertRaises(ValueError):
                check()

    def test_all_pair_controls(self):
        rows = roster()
        self.assertFalse(any(r["gold"] == "C" for r in rows if r["split"] != "test"))
        cases = [r for r in rows if r["split"] == "test"]
        self.assertEqual(len(cases), 432)
        groups = {}
        for r in cases:
            groups.setdefault((r["domain"], r["axis"]), []).append(r["gold"])
        for domain in DOMAINS:
            for axis in AXES:
                self.assertCountEqual(groups[domain, axis], "ABCC")

    def test_selection_never_trades_one_new_error_for_two_gains(self):
        options = {"plain": "BAA", "conservative": "ABB"}
        self.assertEqual(select("AAA", "ABB", options), "native")
        options["conservative"] = "AAA"
        self.assertEqual(select("AAA", "ABB", options), "conservative")
