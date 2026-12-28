"""Do not drop contradictory records or substitute one field for a different one."""

import unittest
from tools.model_checks.prose_128 import interpret


class ProseChecks(unittest.TestCase):
    def test_ambiguity_is_not_a_negative_decision(self) -> None:
        for domain, facts, question in [
            ("software", "Accept builds above 41. Accept builds below 41.", "Build 42 is {}."),
            (
                "entity",
                "At 08:00 Leo held R1 and Eve held R1. Leo and Eve swapped at 09:15.",
                "At 10:00 Leo held {}.",
            ),
            (
                "entity",
                "At 08:00 Leo held R1 and Eve held B2. Leo and Eve did not swap at 09:15.",
                "At 10:00 Leo held {}.",
            ),
            ("time", "Valid from day 22 through day 14.", "On day 23 it is {}."),
            (
                "missing",
                "Invoice 1: tax 50 cents. Invoice 1: tax 70 cents. Invoice 2: tax 42 cents.",
                "The tax on invoice 1 in cents is {}.",
            ),
            (
                "planning",
                "Paint requires Sand. Sand requires Paint. No tasks done.",
                "The next task is {}.",
            ),
            (
                "planning",
                "Paint requires Sand. Move requires Load. No tasks done.",
                "The next task is {}.",
            ),
        ]:
            with self.subTest(domain=domain, facts=facts):
                self.assertIsNone(interpret(domain, facts, question))

    def test_boundary_polarity(self) -> None:
        for policy in ("Accept builds above 41.", "Reject builds at or below 41."):
            for build, expected in [(40, "rejected"), (41, "rejected"), (42, "accepted")]:
                result = interpret("software", policy, f"Build {build} is {{}}.")
                self.assertIsNotNone(result)
                assert result
                self.assertEqual(result.value, expected)
