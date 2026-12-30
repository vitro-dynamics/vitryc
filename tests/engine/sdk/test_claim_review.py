"""End-to-end, independently sourced single-record decisions and receipt replay."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from vitryc.commands.cli import main
from vitryc.sdk.claims import FORMAT, review_claim, review_corroborated, review_signed


class ClaimReview(unittest.TestCase):
    def setUp(self):
        ref = dict(source="warehouse", subject="order-41", revision="v7")
        self.request = dict(
            expected=ref,
            at=20,
            known=25,
            claim=10,
            op="le",
            field="stock",
            positive="ship",
            negative="hold",
            proposal="ship",
        )
        self.record = dict(ref=ref.copy(), valid_from=1, valid_until=40, seen=5, revocation=None)
        self.snapshot = dict(format=FORMAT, known=25, record=self.record, fields={"stock": 8})
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_non_answer_is_not_a_false_claim(self):
        for proposal, reason, verdict in [
            ("hold", "supported", "hold"),
            ("ship", "contradicted", "unknown"),
            ("unknown", "abstained", "unknown"),
        ]:
            r = review_claim(dict(self.request, proposal=proposal), self.snapshot)
            self.assertEqual((r["reference"], r["reason"], r["verdict"]), ("hold", reason, verdict))
        with self.assertRaises(ValueError):
            review_claim(dict(self.request, positive="unknown"), self.snapshot)
        with self.assertRaises(ValueError):
            review_claim(dict(self.request, proposal="wait"), self.snapshot)

    def test_operator_direction_and_missing_facts(self):
        # Expected truth, not a recomputation with the policy evaluator. Include
        # both noncommutative comparisons and the exact threshold boundary.
        for op, claim, fact, positive in [
            ("eq", "007", "7", False),
            ("ne", "007", "7", True),
            ("le", 8, 8, True),
            ("lt", 8, 8, False),
            ("lt", 7, 8, True),
            ("le", 10, 8, False),
            ("sum_le", [5, 3], 8, True),
            ("sum_le", [5, 4], 8, False),
            ("in", "a", ["b", "a"], True),
            ("in", "b", [], False),
            ("subset", ["a"], ["a", "b"], True),
            ("subset", ["a", "b"], ["a"], False),
        ]:
            with self.subTest(op=op, claim=claim, fact=fact):
                request = dict(self.request, op=op, claim=claim)
                receipt = review_claim(request, dict(self.snapshot, fields={"stock": fact}))
                self.assertEqual(receipt["reference"], "ship" if positive else "hold")
                self.assertEqual(receipt["verdict"], "ship" if positive else "unknown")
                absent = review_claim(request, dict(self.snapshot, fields={}))
                self.assertEqual(
                    (absent["reference"], absent["reason"]), ("unknown", "missing_field")
                )

    def test_bad_binding_or_absence_never_refutes(self):
        for reason, record in [
            ("unavailable", None),
            ("stale", dict(self.record, valid_until=20)),
            ("revoked", dict(self.record, revocation=[12, 25])),
            ("wrong_revision", dict(self.record, ref=dict(self.record["ref"], revision="v5"))),
            ("wrong_source", dict(self.record, ref=dict(self.record["ref"], source="store"))),
            ("wrong_subject", dict(self.record, ref=dict(self.record["ref"], subject="order-42"))),
            ("missing_field", self.record),
        ]:
            fields = {} if reason in ("unavailable", "missing_field") else {"stock": 8}
            r = review_claim(self.request, dict(self.snapshot, record=record, fields=fields))
            self.assertEqual(
                (r["reason"], r["reference"], r["verdict"]), (reason, "unknown", "unknown")
            )
        with self.assertRaises(ValueError):
            review_claim(self.request, dict(self.snapshot, known=24))

    def test_replay_binds_unchanged_conclusion_to_exact_fact_and_question(self):
        receipt = review_claim(self.request, self.snapshot)
        self.assertNotIn("stock", json.dumps(receipt))
        for changed in [
            review_claim(self.request, dict(self.snapshot, fields={"stock": 7})),
            review_claim(dict(self.request, at=21), self.snapshot),
            dict(receipt, reference="ship"),
        ]:
            with self.assertRaises(ValueError):
                review_claim(self.request, self.snapshot, check=json.dumps(changed).encode())

    def test_cli_exit_codes_and_recheck(self):
        question = self.root / "question"
        source = self.root / "source"
        saved = self.root / "receipt"
        source.write_text(json.dumps(self.snapshot))

        def cli(*more):
            buff = io.StringIO()
            with (
                patch("sys.argv", ["vitryc", "review-claim", str(question), str(source), *more]),
                contextlib.redirect_stdout(buff),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                return main(), buff.getvalue()

        for label, code in [("hold", 0), ("unknown", 3), ("ship", 1)]:
            question.write_text(json.dumps(dict(self.request, proposal=label)))
            status, text = cli("--trusted-local")
            self.assertEqual(status, code)
            saved.write_text(text)
            self.assertEqual(cli("--trusted-local", "--check", str(saved)), (status, text))
        saved.write_text("{}")
        self.assertEqual(cli("--trusted-local", "--check", str(saved))[0], 2)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "OpenSSH required")
    def test_two_sources_require_distinct_verified_keys_and_matching_eligible_facts(self):
        allowed = self.root / "allowed"
        keys = [self.root / name for name in ("warehouse", "counter")]
        for key in keys:
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)

        def signed(name, key, stock, **changes):
            record = dict(self.record, ref=dict(self.record["ref"], source=name), **changes)
            data = self.root / (name + ".json")
            sig = data.with_suffix(".json.sig")
            sig.unlink(missing_ok=True)
            data.write_text(json.dumps(dict(self.snapshot, record=record, fields={"stock": stock})))
            subprocess.run(
                ["ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", FORMAT, data], check=True
            )
            return data.read_bytes(), sig

        primary, sig = signed("warehouse", keys[0], 8)

        def check(stock=8, key=keys[1], saved=None, **changes):
            allowed.write_text(
                "warehouse "
                + keys[0].with_suffix(".pub").read_text()
                + "counter "
                + key.with_suffix(".pub").read_text()
            )
            other, other_sig = signed("counter", key, stock, **changes)
            return review_corroborated(
                self.request,
                primary,
                signature=sig,
                witness_source="counter",
                witness=other,
                witness_signature=other_sig,
                allowed_signers=allowed,
                check=saved,
            )

        matched = check()
        self.assertEqual((matched["corroboration"], matched["reason"]), ("matched", "contradicted"))
        saved = json.dumps(matched).encode()
        self.assertEqual(check(saved=saved), matched)
        for stock in (7, 12):  # same threshold result or opposite; both disagree on the fact
            conflict = check(stock)
            self.assertEqual(
                (conflict["reason"], conflict["reference"], conflict["verdict"]),
                ("evidence_conflict", "unknown", "unknown"),
            )
        with self.assertRaises(ValueError):
            check(7, saved=saved)
        with self.assertRaisesRegex(ValueError, "different signing key"):
            check(key=keys[0])
        self.request["proposal"] = "hold"
        self.assertEqual(check()["verdict"], "hold")
        stale = check(valid_until=20)
        self.assertEqual(matched["binding"], "eligible")
        self.assertEqual(stale["binding"], "incomplete")
        self.assertEqual(
            (stale["primary_binding"], stale["witness_binding"]), ("eligible", "stale")
        )
        self.assertEqual(
            (stale["reason"], stale["verdict"], stale["witness_reason"]),
            ("evidence_incomplete", "unknown", "stale"),
        )

    @unittest.skipUnless(shutil.which("ssh-keygen"), "OpenSSH required")
    def test_verify_signed_source_bytes_before_comparing(self):
        key = self.root / "source"
        data = self.root / "data"
        allowed = self.root / "allowed"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        allowed.write_text("warehouse " + key.with_suffix(".pub").read_text())
        data.write_text(json.dumps(self.snapshot))
        subprocess.run(
            ["ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", FORMAT, data], check=True
        )

        def check(raw):
            return review_signed(
                self.request, raw, signature=data.with_suffix(".sig"), allowed_signers=allowed
            )

        self.assertEqual(check(data.read_bytes())["reason"], "contradicted")
        with self.assertRaises(ValueError):
            check(data.read_bytes().replace(b'"stock": 8', b'"stock": 80'))
        self.request["expected"]["source"] = "unapproved"
        with self.assertRaises(ValueError):
            check(data.read_bytes())
