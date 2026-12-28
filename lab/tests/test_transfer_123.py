"""The corrected regression panel must neither suggest totals nor mask direction errors."""

import unittest

from tools.model_checks.repair_123 import read_value
from tools.model_checks.transfer_123 import plan


class Transfer123(unittest.TestCase):
    def test_totals_only_appear_in_their_own_claims(self) -> None:
        subjects, jobs, _ = plan()
        for s in subjects:
            if s.domain != "math":
                continue
            for job in jobs:
                subject, claim, *_ = job["id"].split("/")
                if subject == s.key:
                    for index, value in enumerate((s.gold, s.foil)):
                        self.assertEqual(value in job["prompt"], claim == str(index), job["id"])

    def test_reversing_direction_fails_off_boundary(self) -> None:
        subjects, _, _ = plan()
        software = [s for s in subjects if s.domain == "software"]
        rules = [(47, ">=", 48), (73, "<", 73), (106, ">", 105), (32, "<=", 32)]
        for s, (build, op, limit) in zip(software, rules, strict=True):
            ledger = dict(build=build, limit=limit, test=op)
            self.assertEqual(read_value(s.domain, ledger, s.facts, s.template), s.gold)
            ledger["test"] = op.translate(str.maketrans("<>", "><"))
            expected = s.gold if build == limit else s.foil
            self.assertEqual(read_value(s.domain, ledger, s.facts, s.template), expected)
