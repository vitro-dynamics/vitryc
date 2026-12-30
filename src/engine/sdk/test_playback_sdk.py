"""Versioned private playback and review reconstruction, without model or server."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vitryc import Vitryc
from vitryc.playback import Packet
from vitryc.types import Document


class PlaybackChecks(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.client = Vitryc.init(self.root, use_case="refund-dispute")
        self.trace: Document = json.loads((self.root / "trace.json").read_bytes())
        self.run = self.trace["run"]
        self.contract = "refund-dispute-v1"
        self.pin = self.client.contract_pin(self.contract)

    def packet(self, source: Document | int, known: int = 15) -> Packet:
        return self.client.playback(
            self.run, source=source, contract=self.contract, pin=self.pin, at=10, known=known
        )

    def test_no_future_observations_or_journal_side_effects(self) -> None:
        old = self.packet(self.trace, 12)
        self.assertEqual(old, self.packet({**self.trace, "events": self.trace["events"][:2]}, 12))
        self.assertNotIn(b"2400", old.data)
        self.assertFalse((self.root / "history.sqlite3").exists())
        self.trace["events"].append(
            dict(self.trace["events"][-1], id="later", at=11, seen=16, facts={"cents": 9999})
        )
        self.assertNotIn(b"9999", self.packet(self.trace, 16).data)

    def test_selected_version_and_clock_parity(self) -> None:
        for i in (1, 2, 3):
            self.client.ingest(
                {**self.trace, "events": self.trace["events"][:i]},
                contract=self.contract,
                expected_version=i - 1,
            )
        pin = self.client.check_journal()["journal_pin"]
        self.assertNotIn(b"2400", self.packet(2).data)
        self.assertNotEqual(self.packet(3).pin, self.packet(self.trace).pin)
        frames = json.loads(self.packet(3).data)["frames"]
        self.assertEqual(
            [(f["known"], f["status"]) for f in frames],
            [(10, "unknown"), (12, "clear"), (15, "violation")],
        )
        for f in frames:
            direct = self.client.replay(self.run, version=3, at=10, known=f["known"])
            self.assertEqual((f["status"], f["next"]), (direct["status"], direct["next"]))
        self.client.check_journal(journal_pin=pin)

    def test_review_matches_source_not_author_or_approval(self) -> None:
        packet = self.packet(self.trace)
        fields = dict(
            format="vitryc-review-1",
            packet=packet.pin,
            before=12,
            after=15,
            previous="clear",
            current="violation",
            disposition="escalate",
            note="Check the corrected amount.",
        )

        def receipt(**overrides: object) -> bytes:
            return json.dumps({**fields, **overrides}).encode()

        self.assertEqual(packet.verify_review(receipt(), pin=packet.pin), fields)
        self.assertEqual(
            packet.verify_review(receipt(note="Unsigned"), pin=packet.pin)["note"], "Unsigned"
        )
        for raw in (
            receipt(packet="0" * 64),
            receipt(before=True),
            receipt(after=13),
            receipt(before=11, previous=None),
            receipt(after=13, current=None),
            receipt(before=11, after=13, previous=None, current=None),
            receipt(previous="approved"),
            receipt(current=False),
            receipt(current="clear"),
            receipt(before=15, after=12),
            receipt(authorized=True),
            receipt(note=" "),
            receipt(disposition="approve"),
            b'{"after":15,' + receipt()[1:],
        ):
            with self.assertRaises(ValueError):
                packet.verify_review(raw, pin=packet.pin)
        self.trace["events"][-1]["facts"]["cents"] = 2500
        with self.assertRaises(ValueError):
            self.packet(self.trace).verify_review(receipt(), pin=packet.pin)

    def test_scope_and_exact_large_values(self) -> None:
        for source in (True, 0, {**self.trace, "run": "other"}, {**self.trace, "engine": "dag-v1"}):
            with self.assertRaises(ValueError):
                self.packet(source)
        with self.assertRaises(ValueError):
            self.client.playback(
                self.run, source=self.trace, contract=self.contract, pin="0" * 64, at=10, known=15
            )
        for cut in (9, True, 2**53):
            with self.assertRaises(ValueError):
                self.packet(self.trace, cut)
        self.trace["events"][0]["facts"]["cents"] = 2**53 + 1
        frame = json.loads(self.packet(self.trace).data)["frames"][0]
        self.assertIn({"key": "cents", "value": "9007199254740993"}, frame["events"][0]["facts"])
