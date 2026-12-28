"""Regression cases where a declared graph alone cannot establish completeness."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import json

from vitryc.journal import archive, history
from vitryc.rules import contracts, investigation
from lab.studies import phase5


class Contracts(unittest.TestCase):
    def setUp(self):
        self.doc = phase5.refund()
        self.submit = next(row for row in self.doc["events"] if row["id"] == "submit")

    def claim(self, known=50):
        return contracts.claim(self.doc, "refund-v1", 41, known)

    def test_no_self_certification(self):
        self.doc["events"] = [r for r in self.doc["events"] if r["id"] != "review"]
        self.submit["requires"].remove("review")
        self.assertEqual(history.snapshot(self.doc, "settle", 41, 70)["status"], "clear")
        result = self.claim(70)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["evidence_state"], "incomplete")
        self.assertEqual(result["missing"], ["review"])
        self.assertEqual(result["missing_links"], ["submit requires review"])
        self.assertIn("Obtain review", result["next"])

    def test_orphan_is_not_proof_of_success_or_failure(self):
        self.submit["requires"].remove("review")
        for when in (50, 70):
            self.assertEqual(self.claim(when)["status"], "unknown")
        self.submit["links"].append("review")
        self.assertEqual(self.claim()["evidence_state"], "inconsistent")
        bound = contracts.bind(self.doc, "refund-v1")
        self.assertEqual(
            investigation.suggest(bound, "settle", 41, 70, [], exact=True)["stop"],
            "resolve contract bindings first",
        )

    def test_absent_root_cannot_be_cleared_or_accused(self):
        self.doc["events"] = [r for r in self.doc["events"] if r["id"] != "settle"]
        self.assertEqual(self.claim(70)["status"], "unknown")
        self.doc["events"] = []
        self.assertEqual(
            set(self.claim()["missing"]), {"request", "review", "submit", "ledger", "settle"}
        )

    def test_incomplete_but_definitive_linked_breach(self):
        self.doc["events"][1]["facts"] = {"refunds": [10001]}
        finding = self.claim(43)
        self.assertEqual(
            (finding["status"], finding["evidence_state"]), ("violation", "incomplete")
        )
        self.assertEqual(finding["next"], [])

    def test_conflict_not_silently_trusted_and_no_future_leak(self):
        for row in self.doc["events"]:
            if row["id"] == "review":
                row["agent"] = "Worker"
        self.assertEqual(self.claim(43)["conflicts"], [])
        result = self.claim(50)
        self.assertEqual(result["conflicts"], ["review: unexpected agent"])
        self.assertEqual((result["status"], result["evidence_state"]), ("unknown", "inconsistent"))

    def test_pinned_requirements_policy_and_root(self):
        for key, bad in [
            ("contract", "dispatch-v1"),
            ("root", "tag"),
            ("requirements", {}),
            ("policies", {}),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                history.validate({**phase5.contract_demo(), key: bad})
        self.doc["policies"]["gate-v1"]["known"]["required"] = "no"
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(phase5.contract_demo()["policies"]["gate-v1"]["known"]["required"], "yes")

    def test_archive_pins_contract_and_cutoffs(self):
        trace = json.loads(Path("lab/fixtures/dispatch.json").read_text())
        bound = contracts.bind(trace, "dispatch-v1")
        with (
            TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"VITRYC_DB": str(Path(tmp) / "test.sqlite")}),
        ):
            first = deepcopy(bound)
            first["events"] = []
            archive.save(first)
            archive.save(bound)
            self.assertEqual(archive.load(trace["run"], 1), first)
            second = archive.load(trace["run"], 2)
            result = history.compare(second, "dispatch", 2, 3, 4)
            self.assertEqual((result["before"], result["after"]), ("unknown", "clear"))
            self.assertEqual(result["revised"], ["reserve"])
            self.assertEqual(
                contracts.claim(second, "dispatch-v1", 2, 3)["next"], ["Read reserve.reserved"]
            )
