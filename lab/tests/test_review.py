"""Controls that keep operational success separate from benchmark accuracy."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.review.content_checks import check
from examples.review.review_pipeline import review
from examples.review.custody import verify
from examples.review.report_scope import CONTRACT, STARTER, corroborate
from neural_lab.review import compare, render
from vitryc import Vitryc


class ReviewChecks(TestCase):
    def test_conflict_is_not_a_vote_or_a_missing_field_join(self):
        request = dict(
            customer="C", account="A", document="D", revision=4, date="2026-01-06", unit="kg"
        )
        source = dict(
            request,
            content="Weight: 90 kg",
            lifecycle="current",
            sources="consistent",
            coverage="complete",
        )
        with TemporaryDirectory() as tmp:
            client = Vitryc.init(Path(tmp) / "p", use_case=STARTER)

            def run(second):
                return corroborate(
                    client, request, source, second, run="trial", pin=client.contract_pin(CONTRACT)
                )

            self.assertEqual(run(source.copy())["content"], source["content"])
            conflict = run(dict(source, content="Weight: 99 kg"))
            self.assertEqual(conflict["conflicts"], ["content"])
            self.assertIsNone(conflict["content"])
            self.assertIsNone(run(None)["content"])
            self.assertIsNone(run(dict(source, revision=3, requested_revision=3))["content"])
            with self.assertRaises(ValueError):
                run(dict(source, revision=True))
            with self.assertRaises(ValueError):
                run(dict(source, content=" "))

    def test_do_not_send_disputes_to_model(self):
        request = dict(
            customer="C", account="A", document="D", revision=4, date="2026-01-06", unit="kg"
        )
        source = dict(request, content="Evidence", lifecycle="current")
        calls = []

        def checker(text, claim, *, claim_first):
            calls.append((text, claim_first))
            return "A" if claim_first else "B"

        with TemporaryDirectory() as tmp:
            client = Vitryc.init(Path(tmp) / "p", use_case=STARTER)
            args = dict(
                run="r",
                pin=client.contract_pin(CONTRACT),
                domain="editing",
                claim="Proposal",
                checker=checker,
            )
            result = review(client, request, source, dict(source, content="Other"), **args)
            self.assertEqual(result["finding"], "withhold")
            self.assertEqual(calls, [])
            result = review(client, request, source, source.copy(), **args)
            self.assertEqual(result["finding"], "review")
            self.assertEqual(calls, [("File D. Evidence", False), ("File D. Evidence", True)])

    def test_transfer_cutoff(self):
        initial = {"A": "1", "B": "2"}
        events = [(1, "A", "B"), (2, "B", "A")]

        def at(step):
            return verify(initial, events, step, "B", "1", participants=["A", "B"])

        self.assertEqual([at(i) for i in range(4)], [False, True, False, None])
        self.assertEqual(initial, {"A": "1", "B": "2"})

    def test_closed_forms_fail_closed(self):
        self.assertEqual(
            check(
                "math",
                "Invoice: fees of 9 cents added to the 2-cent subtotal.",
                "The total is 11 cents.",
            ),
            "A",
        )
        self.assertEqual(
            check(
                "math",
                "Invoice: fees of 9 cents added to the 2-cent subtotal. Plus tax.",
                "The total is 11 cents.",
            ),
            "review",
        )
        self.assertEqual(
            check("software", "Build floor 7 (inclusive).", "Accept iff build > 6."), "A"
        )
        self.assertEqual(
            check("planning", "pack follows pack; dispatch comes last.", "Start with pack."),
            "review",
        )
        self.assertEqual(
            check("time", "Permit window: days 2 through 7, both included.", "Day 7: expired."), "B"
        )
        self.assertIsNone(check("editing", "Report", "Claim"))

    def test_reversed_letter_semantics(self):
        self.assertEqual(compare(1, -2)["unanimous"], "A")
        self.assertEqual(compare(-1, 2)["paired"], "B")
        self.assertEqual(compare(1, 1)["paired"], "review")
        self.assertEqual(compare(1, 2)["unanimous"], "review")
        with self.assertRaises(ValueError):
            compare(1, float("nan"))
        with self.assertRaises(ValueError):
            render("", "claim")
