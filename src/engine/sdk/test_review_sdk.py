"""Exercise the public report API against the packaged project, with no model or lab."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from vitryc import Vitryc, review


class StructuredChecks(unittest.TestCase):
    def test_unknown_is_not_an_explicit_blank_or_zero(self) -> None:
        records = {("A", "fee"): 90, ("B", "fee"): None, ("B", "setup"): 0}

        def match(key: str, amount: int | None) -> bool | None:
            return review.verify_cents(records, subject=key, field="fee", claimed=amount)

        self.assertIs(match("B", 90), False)
        self.assertIs(match("B", 0), False)
        self.assertIs(match("B", None), True)
        self.assertIsNone(match("C", None))
        with self.assertRaises(ValueError):
            match("B", False)

    def test_boundaries_and_extensions(self) -> None:
        for op, expected in (("gt", [106]), ("ge", [105, 106]), ("lt", [104]), ("le", [104, 105])):
            self.assertEqual(
                [n for n in range(104, 107) if review.build_allowed(n, bound=op, limit=105)],
                expected,
            )
        for day in range(19, 30):
            for spec in ({"through": 24}, {"duration": 4}):
                self.assertEqual(
                    review.valid_on(day, start=21, extension=2, **spec), day in range(21, 27)
                )
        for spec in (
            {},
            {"duration": 0},
            {"through": 20},
            {"duration": 4, "through": 24},
            {"duration": True},
        ):
            with self.assertRaises(ValueError):
                review.valid_on(25, start=21, **spec)

    def test_parallel_steps_and_inconsistent_evidence(self) -> None:
        deps = {"assemble": set(), "inspect": {"assemble"}, "pack": {"inspect"}, "log": {"inspect"}}
        self.assertEqual(review.ready_steps(deps, completed={"assemble"}), ("inspect",))
        self.assertEqual(
            review.ready_steps(deps, completed={"assemble", "inspect"}), ("log", "pack")
        )
        self.assertEqual(review.ready_steps(deps, completed=set(deps)), ())
        for graph, done in [
            (deps, {"pack"}),
            ({"a": {"b"}}, set()),
            ({"a": {"b"}, "b": {"a"}}, set()),
        ]:
            with self.assertRaises(ValueError):
                review.ready_steps(graph, completed=done)


class ReportChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = Vitryc.init(Path(tmp.name) / "project", use_case="report-scope")
        self.request = review.Request(
            customer="C", account="A", document="D", revision=2, date="2024-02-29", unit="kg"
        )
        self.record = review.Report(**self.request, lifecycle="current", content="Weight: 3 kg")
        self.scope = dict(
            run="check", at=123, known=456, pin=self.client.contract_pin(review.CONTRACT)
        )

    def test_study_and_installed_contract_pins_are_identical(self):
        from examples.review.report_scope import STARTER

        with TemporaryDirectory() as tmp:
            other = Vitryc.init(Path(tmp) / "reference", use_case=STARTER)
            self.assertEqual(self.scope["pin"], other.contract_pin(review.CONTRACT))

    def test_custom_contract_cannot_expand_eligibility(self):
        from examples.review.report_scope import STARTER

        starter = json.loads(STARTER.read_text(encoding="utf-8"))
        policy = starter["contracts"][review.CONTRACT]["policies"]["eligible-v1"]
        policy["known"]["required_state"] = "withdrawn"
        retired = dict(self.record, lifecycle="withdrawn")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.json"
            path.write_text(json.dumps(starter), encoding="utf-8")
            client = Vitryc.init(Path(tmp) / "changed", use_case=path)
            scope = dict(self.scope, pin=client.contract_pin(review.CONTRACT))
            with self.assertRaisesRegex(ValueError, "ineligible"):
                review.corroborate(client, self.request, retired, retired.copy(), **scope)

    def test_gate_receives_only_the_scoped_snapshot(self):
        extra = dict(
            self.record, requested_document="fake", required_state="override", other="private"
        )
        with patch.object(self.client, "gate", wraps=self.client.gate) as gate:
            result = review.corroborate(self.client, self.request, extra, self.record, **self.scope)
        self.assertEqual(
            result, dict(status="clear", conflicts=[], missing=[], content="Weight: 3 kg")
        )
        trace = gate.call_args.args[0]
        event = trace["events"][0]
        self.assertEqual((event["at"], event["seen"]), (123, 456))
        self.assertEqual(event["facts"]["requested_document"], "D")
        for secret in ("Weight:", "fake", "override", "private"):
            self.assertNotIn(secret, json.dumps(trace))

    def test_no_partial_join_or_disputed_text_on_any_route(self):
        row = dict(self.record, sources="consistent", coverage="complete")
        left = row.copy()
        del left["document"]
        right = row.copy()
        del right["content"]
        stale = dict(row, revision=1, requested_revision=1)
        retired = dict(row, lifecycle="withdrawn", required_state="withdrawn")
        checker = Mock(side_effect=AssertionError("must not run"))
        for first, second, status in [
            (left, right, "unknown"),
            (row, None, "unknown"),
            (stale, stale.copy(), "violation"),
            (retired, retired.copy(), "violation"),
            (row, dict(right, unit="lbs"), "violation"),
            (row, dict(row, content="Weight: 4 kg"), "violation"),
        ]:
            for a, b in ((first, second), (second, first)):
                result = review.review(
                    self.client,
                    self.request,
                    a,
                    b,
                    **self.scope,
                    domain="editing",
                    claim="private",
                    checker=checker,
                )
                self.assertEqual(
                    (result["path"], result["finding"], result["status"]),
                    ("scope", "withhold", status),
                )
                self.assertNotIn("Weight:", json.dumps(result))
                self.assertNotIn("private", json.dumps(result))
        evidence = review.corroborate(self.client, self.request, left, right, **self.scope)
        self.assertEqual(evidence["missing"], ["content", "document"])
        evidence = review.corroborate(
            self.client, self.request, row, dict(right, unit="lbs"), **self.scope
        )
        self.assertEqual((evidence["missing"], evidence["conflicts"]), (["content"], ["unit"]))

    def test_malformed_inputs_do_not_reach_checker(self):
        checker = Mock(side_effect=AssertionError("must not run"))
        for changes in (
            dict(request={}),
            dict(request=dict(self.request, date="2023-02-29")),
            dict(registry=dict(self.record, revision=True)),
            dict(archive=dict(self.record, content=" ")),
            dict(registry=dict(self.record, document="D\x00")),
            dict(at=True),
            dict(known=122),
            dict(pin="bad"),
            dict(claim="\n"),
            dict(domain="maht"),
            dict(domain=None),
            dict(claim="x" * 4097),
            dict(archive=dict(self.record, content="x" * 65537)),
        ):
            params = dict(
                request=self.request,
                registry=self.record,
                archive=self.record.copy(),
                domain="editing",
                claim="claim",
                checker=checker,
                **self.scope,
            )
            with self.subTest(keys=list(changes)), self.assertRaises(ValueError):
                review.review(self.client, **{**params, **changes})

    def test_closed_rules_never_fall_through(self):
        checker = Mock(side_effect=AssertionError("must not run"))
        for domain, text, positive, negative in [
            (
                "math",
                "Surcharge 2 cents; merchandise 4 cents. No other charges.",
                "Charge 6 cents in all.",
                "Charge 4 cents in all.",
            ),
            (
                "software",
                "Build floor 12 (exclusive).",
                "Accept iff build >= 13.",
                "Accept iff build > 13.",
            ),
            (
                "planning",
                "pack follows inspect; dispatch comes last.",
                "Start with inspect.",
                "Start with pack.",
            ),
            (
                "tools",
                "Lookup service: lookup. Booking service: schedule. Task: status query.",
                "Call lookup.",
                "Call schedule.",
            ),
            (
                "time",
                "Permit window: days 4 through 5, both included.",
                "Day 5: valid.",
                "Day 5: expired.",
            ),
        ]:
            record = dict(self.record, content=text)
            for claim, expected in [
                (positive, "A"),
                (negative, "B"),
                (negative + " Extra.", "review"),
            ]:
                result = review.review(
                    self.client,
                    self.request,
                    record,
                    record.copy(),
                    **self.scope,
                    domain=domain,
                    claim=claim,
                    checker=checker,
                )
                self.assertEqual(result, dict(path="rule", finding=expected))

    def test_checker_only_sees_agreed_facts_and_claim(self):
        args = (self.client, self.request, self.record, self.record.copy())
        opts = dict(domain="editing", claim="proposal", **self.scope)
        self.assertEqual(
            review.prepare(*args, **opts),
            dict(path="model", facts="File D. Weight: 3 kg", claim="proposal"),
        )
        self.assertEqual(review.review(*args, **opts), dict(path="manual", finding="review"))
        for answers, expected in [
            ("AA", "A"),
            ("BB", "B"),
            ("AB", "review"),
            (["A", None], "review"),
            (["yes", "yes"], "review"),
        ]:
            checker = Mock(side_effect=list(answers))
            result = review.review(*args, **opts, checker=checker)
            self.assertEqual(result, dict(path="model", finding=expected))
            self.assertEqual(
                checker.call_args_list,
                [
                    (("File D. Weight: 3 kg", "proposal"), {"claim_first": order})
                    for order in (False, True)
                ],
            )
        with self.assertRaises(TimeoutError):
            review.review(*args, **opts, checker=Mock(side_effect=TimeoutError))


class CustodyChecks(unittest.TestCase):
    def test_cutoff_is_not_permission_to_ignore_malformed_suffix(self):
        initial = {"Ana": "1", "Bo": "2", "Cam": "3"}
        swaps = [(1, "Ana", "Bo"), (2, "Bo", "Cam")]
        roster = list(initial)

        def check(cut, events=swaps, inventory=initial, participants=roster):
            return review.verify_custody(
                inventory, events, cut, "Bo", "1", participants=participants
            )

        self.assertEqual([check(t) for t in range(4)], [False, True, False, None])
        self.assertIsNone(check(True))
        self.assertIsNone(check(1, participants=["Ana", "Bo", "Bo"]))
        self.assertIsNone(check(1, inventory=dict(initial, Bo="1")))
        for bad in (
            (1, "Ana", "Bo"),
            (True, "Bo", "Cam"),
            (2, "Bo", "Bo"),
            (2, "Bo", "Unknown"),
            (2, "Ana"),
            (2, "Bo", []),
        ):
            self.assertIsNone(check(1, [swaps[0], bad]))
        self.assertEqual(initial, {"Ana": "1", "Bo": "2", "Cam": "3"})
