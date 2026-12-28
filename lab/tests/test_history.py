from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from vitryc.journal import archive
from lab.studies import phase5
from vitryc.journal.history import snapshot, timeline, validate


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.doc = phase5.refund()

    def view(self, known, at=41, target="settle"):
        return snapshot(self.doc, target, at, known)

    def test_two_clocks_and_no_future_facts(self):
        early = self.view(43)
        self.assertEqual(early["missing"], ["review"])
        self.assertEqual(early["status"], "unknown")
        self.assertNotIn("Approver", json.dumps(early))
        self.assertEqual(self.view(50)["status"], "clear")
        self.assertEqual(self.view(69)["status"], "clear")
        self.assertEqual(self.view(70)["status"], "violation")
        self.assertEqual(self.view(70, 39)["missing"], ["settle"])
        self.assertEqual(self.view(70, 40)["status"], "violation")
        self.assertEqual(self.view(70, 40)["potentially_affected"], ["settle", "submit"])
        self.doc["events"] = self.doc["events"][:-2]
        self.assertEqual(early, self.view(43))

    def test_independent_targets_and_context(self):
        self.assertEqual(self.view(50, target="tag")["status"], "violation")
        self.assertEqual(self.view(50, target="notify")["status"], "clear")
        self.assertEqual(self.view(70, target="ledger")["status"], "clear")
        self.assertEqual(self.view(70)["earliest_observed"], ["review"])
        self.assertEqual(self.view(70)["potentially_affected"], ["notify", "settle", "submit"])
        self.assertNotIn("tag", self.view(70)["failed"])
        self.assertEqual(timeline(self.doc, "settle", 41)[-1]["seen"], 70)

    def test_incomplete_check_and_time_order(self):
        self.doc["events"][1]["facts"] = {}
        self.assertEqual(self.view(50)["pending"], ["ledger"])
        self.assertEqual(self.view(50)["status"], "unknown")
        self.assertEqual(self.view(70)["status"], "violation")
        self.doc["events"][1].update(at=31, seen=32)
        self.assertIn("submit", self.view(50)["failed"])

    def test_invalid_and_duplicate_versions(self):
        for update in [
            {"seen": 19},
            {"at": 19},
            {"policy": "not-bound"},
            {"facts": {"required": "yes"}},
            {"requires": ["settle"]},
            {"links": ["request"]},
            {"at": True},
        ]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                doc["events"][-1].update(update)
                validate(doc)
        cycle = deepcopy(self.doc)
        cycle["events"][0]["requires"] = ["settle"]
        with self.assertRaises(ValueError):
            validate(cycle)
        self.doc["events"].append(self.doc["events"][-1])
        with self.assertRaises(ValueError):
            validate(self.doc)

    def test_replay_unordered_and_tied_departures(self):
        before = self.view(70)
        self.doc["events"].reverse()
        self.assertEqual(before, self.view(70))
        self.assertEqual(phase5.concurrency()["earliest_tied_nodes"], {"ledger,review": 24})

    def test_archive_round_trip_and_no_backdating(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"VITRYC_DB": str(Path(tmp) / "store.sqlite")}),
        ):
            first = {**self.doc, "events": self.doc["events"][:-1]}
            self.assertTrue(archive.save(first)["created"])
            self.assertFalse(archive.save(first)["created"])
            self.assertEqual(archive.save(self.doc)["version"], 2)
            run = first["run"]
            self.assertEqual(archive.load(run, 1), first)
            self.assertEqual(snapshot(archive.load(run, 1), "settle", 41, 100)["status"], "clear")
            self.assertEqual(
                snapshot(archive.load(run, 2), "settle", 41, 100)["status"], "violation"
            )
            for doc in [
                first,
                {**self.doc, "model": "new"},
                {**self.doc, "events": [*self.doc["events"], dict(self.doc["events"][0], seen=68)]},
            ]:
                with self.assertRaises(ValueError):
                    archive.save(doc)
            self.assertEqual(len(archive.catalog()), 2)
            with self.assertRaises(ValueError):
                archive.load("other", 1)

    def test_phase5_controls(self):
        independent = phase5.independent()
        self.assertEqual(independent["counts"], {"clear": 5, "violation": 4, "unknown": 3})
        self.assertEqual(independent["mismatches"], 0)
        self.assertEqual(phase5.interventions()["minimum_blocks"], [["submit"]])
        self.assertTrue(
            all(r["indexed_status"] == r["full_status"] for r in phase5.strategy_scale()["rows"])
        )
        self.assertEqual(
            phase5.alternatives()["hypothetical_review_responses"],
            {"yes": "clear", "no": "violation"},
        )
        example = Path(__file__).resolve().parents[1] / "fixtures" / "refund-graph.json"
        self.assertEqual(json.loads(example.read_text()), self.doc)
