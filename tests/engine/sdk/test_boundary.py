"""Boundary regressions: identical proposals, different host-side evidence."""

from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from lab.neural.boundary import panel
from lab.neural.boundary_audit import _host
from vitryc.observation.binding import RecordRef, RecordStatus, bind_decision


class TestBinding(TestCase):
    ref = RecordRef("registry", "A", "7")
    status = RecordStatus(ref, valid_from=10, valid_until=30, seen=12, revocation=None)

    def decide(self, status, at=20, known=25):
        return bind_decision("unequal", expected=self.ref, observed=status, at=at, known=known)

    def test_two_clocks_and_half_open_window(self):
        revoked = replace(self.status, revocation=(18, 22))
        for at, known, reason in [
            (9, 25, "not_yet_valid"),
            (10, 11, "not_seen"),
            (10, 12, "eligible"),
            (17, 25, "eligible"),
            (18, 21, "eligible"),
            (18, 22, "revoked"),
            (30, 25, "stale"),
        ]:
            with self.subTest(at=at, known=known):
                result = self.decide(revoked, at, known)
                self.assertEqual(result.reason, reason)
                self.assertEqual(result.proposal, "unequal")
                self.assertEqual(result.verdict, "unequal" if reason == "eligible" else "unknown")

    def test_same_output_never_proves_identity(self):
        self.assertEqual(self.decide(None).verdict, "unknown")
        for key in ("subject", "source", "revision"):
            record = replace(self.status, ref=replace(self.ref, **{key: "different"}))
            self.assertEqual(self.decide(record).reason, "wrong_" + key)
            self.assertEqual(self.decide(record).verdict, "unknown")
        self.assertEqual(self.decide(self.status, at=29).verdict, "unequal")

    def test_bad_clocks_are_not_observations(self):
        for change in [
            dict(valid_until=10),
            dict(seen=True),
            dict(revocation=(3,)),
            dict(revocation=(1, -1)),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.status, **change)
        with self.assertRaises(ValueError):
            self.decide(self.status, known=False)

    def test_twin_prompts_cannot_expose_status(self):
        items = [("A", "1"), ("B", "2"), ("C", "3"), ("D", "4")]
        with patch("lab.neural.boundary._domains", return_value={"Currency": items}):
            rows = panel(None)
        seen = set()
        for a, b in zip(rows[::8], rows[1::8], strict=True):
            self.assertEqual(a["prompt"], b["prompt"])
            self.assertEqual(a["claim"], b["claim"])
            for row in (a, b):
                ref, status = _host(row)
                result = bind_decision("equal", expected=ref, observed=status, at=20, known=25)
                self.assertEqual(result.verdict, "equal" if row is a else "unknown")
                if row is b:
                    self.assertEqual(result.reason, b["status"])
                    seen.add(result.reason)
        self.assertEqual(seen, {"stale", "revoked", "wrong_subject", "unavailable"})
