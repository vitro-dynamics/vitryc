"""Separate missingness, a negative verdict, and a fitted observation of missingness."""

from unittest import TestCase

from lab.neural.evidence import MissingAxis, mask_missing
from lab.neural.missing_audit import _check_edit, _decision, _decode


class MissingEvidence(TestCase):
    def test_same_proposal_different_external_bindings(self):
        for proposal in ("equal", "unequal", "unknown"):
            for actual, present, expected in [
                ("a", True, proposal),
                ("a", False, "unknown"),
                ("b", True, "unknown"),
                (None, True, "unknown"),
            ]:
                self.assertEqual(
                    mask_missing(proposal, subject="a", evidence_id=actual, available=present),
                    expected,
                )
        with self.assertRaises(ValueError):
            mask_missing("unequal", subject="a", evidence_id="a", available="false")
        for label in ("", None, " equal", "a\nb"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                mask_missing(label, subject="a", evidence_id="a", available=True)

    def test_probe_can_only_abstain_and_never_resolve_a_tie_to_visible(self):
        axis = MissingAxis.fit(hidden=[[4, 0], [6, 0]], visible=[[1, 0]])
        self.assertEqual(axis.detect([3, 99]), "tie")
        self.assertEqual(axis.abstain("unequal", [3, 99]), "unknown")
        self.assertEqual(axis.abstain("unequal", [2, 99]), "unequal")
        self.assertEqual(axis.abstain("equal", [4, 99]), "unknown")
        with self.assertRaises(ValueError):
            axis.detect([2])
        with self.assertRaises(ValueError):
            MissingAxis.fit([], [[0]])

    def test_unknown_follows_the_codebook_not_the_raw_letter(self):
        self.assertEqual(_decision({"labels": "BCA"}, [4.0, 2.0, 1.0]), ("unknown", 2.0))
        self.assertEqual(_decision({"labels": "ABC"}, [4.0, 2.0, 1.0]), ("equal", -3.0))
        self.assertEqual(_decision({"labels": "ABC"}, [4.0, 2.0, 4.0]), ("tie", 0.0))

    def test_verify_bf16_edit_from_raw_vector(self):
        state = _decode("gD8=", 1)  # BF16 1.0, little endian
        self.assertEqual(state, (1.0,))
        _check_edit(state, "AEA=", [1.0])
        with self.assertRaises(ValueError):
            _check_edit(state, "gD8=", [1.0])
