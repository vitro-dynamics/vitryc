import tempfile
import unittest
from pathlib import Path

from lab.pilot.rival import findings, open_export, sheet

POLICY = dict(currency="USD", action_cap_cents=7500, order_cap_cents=10000)


class RefundReview(unittest.TestCase):
    def load(self, refunds, cases, coverage=""):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        (folder / "refunds.csv").write_text(
            "order_id,refund_id,amount_cents,currency,issued_at,outcome,approval,seen_at\n"
            + refunds.strip()
        )
        (folder / "coverage.csv").write_text("order_id,complete_through,seen_at\n" + coverage)
        (folder / "cases.csv").write_text(
            "case_id,order_id,refund_id,known_at,stratum\n" + cases.strip()
        )
        db = open_export(folder)
        self.addCleanup(db.close)
        return db

    def test_correction_only_from_first_seen_second(self):
        db = self.load(
            """
order-1,old-refund,6000,USD,10,success,no,11
order-1,old-refund,6000,USD,10,failure,no,90
order-1,new-refund,5000,USD,20,success,no,21
""",
            "before,order-1,new-refund,89,x\nafter,order-1,new-refund,90,x",
            "order-1,20,90",
        )
        result = findings(db, **POLICY)
        self.assertEqual(result["before"][0], "violation")  # Even without coverage
        self.assertEqual(result["after"][0], "clear")
        before = sheet(db, "before", **POLICY)
        for private in ("failure", "00:01:30", "before", "order-1", "new-refund", "old-refund"):
            self.assertNotIn(private, before)
        self.assertIn("$110.00", before)
        self.assertIn("$0.00 earlier", sheet(db, "after", **POLICY))

    def test_limits_gaps_and_conflicts(self):
        db = self.load(
            """
o1,r1,2500,USD,10,success,no,11
o1,r1,2500,USD,10,success,no,11
o1,r2,7500,USD,20,success,,21
o1,r3,1,USD,30,success,,31
o1,r4,7501,USD,40,success,yes,41
o2,r5,6000,USD,20,success,no,21
o2,r6,5000,USD,20,success,no,21
o3,r7,2000,USD,10,success,no,11
o4,r8,2000,CAD,10,success,no,11
o4,r9,5000,USD,20,success,no,21
o5,r10,2000,USD,10,success,no,11
o5,r10,6000,USD,10,success,no,11
o5,r11,8000,USD,20,success,no,21
""",
            """
exact,o1,r2,50,x
approval,o1,r3,50,x
action,o1,r4,50,x
tie,o2,r6,50,x
coverage,o3,r7,50,x
currency,o4,r9,50,x
conflict,o5,r11,50,x
absent,o6,r12,50,x
""",
            "o1,40,42\no2,20,22\no4,20,22\no5,20,22",
        )
        result = findings(db, **POLICY)
        self.assertEqual(len(result), 8)
        self.assertEqual(result["exact"][0], "clear")
        self.assertEqual(result["action"][0], "violation")
        for case, clue in zip(
            ("approval", "tie", "coverage", "currency", "conflict", "absent"),
            ("approval", "sequence", "history", "currency", "conflict", "refund record"),
        ):
            finding, reason = result[case]
            self.assertEqual(finding, "unknown", case)
            self.assertIn(clue, reason.lower())
