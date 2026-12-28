"""Review ingestion controls on a fresh Unix-socket PostgreSQL cluster."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
from psycopg.conninfo import make_conninfo

from vitryc import VersionConflict, Vitryc
from vitryc.playback import Packet

from .check import cluster, install
from .reviews import ReviewStream


def example_packet() -> Packet:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "example"
        client = Vitryc.init(path, use_case="refund-dispute")
        trace = json.loads((path / "trace.json").read_bytes())
        key = "refund-dispute-v1"
        return client.playback(
            "dispute-S17", source=trace, contract=key, pin=client.contract_pin(key), at=10, known=15
        )


def sample_note(packet: Packet, note: str = "private-note") -> bytes:
    return json.dumps(
        {
            "format": "vitryc-review-1",
            "packet": packet.pin,
            "before": 12,
            "after": 15,
            "previous": "clear",
            "current": "violation",
            "disposition": "escalate",
            "note": note,
        }
    ).encode()


class ReviewChecks(unittest.TestCase):
    owner: str
    writer: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner = cls.enterClassContext(cluster())
        install(cls.owner)
        cls.writer = make_conninfo(cls.owner, user="app_writer")

    def setUp(self) -> None:
        packet = example_packet()
        self.store = ReviewStream(self.writer, uuid4(), uuid4(), packet, packet.pin)
        self.note = sample_note(packet)

    def test_retry_isolation_and_wrong_findings(self) -> None:
        submission = uuid4()
        first = self.store.append(self.note, submission=submission, expected_version=0)
        self.store.append(
            sample_note(self.store.packet, "Another note"), submission=uuid4(), expected_version=1
        )
        self.assertEqual(
            self.store.append(self.note, submission=submission, expected_version=0), first
        )
        self.assertEqual(len(self.store.read()), 2)
        self.assertEqual(replace(self.store, project=uuid4()).read(), ())
        self.assertEqual(replace(self.store, stream=uuid4()).read(), ())
        with self.assertRaises(VersionConflict):
            self.store.append(
                sample_note(self.store.packet, "changed"), submission=submission, expected_version=0
            )
        with self.assertRaises(ValueError):
            self.store.append(
                self.note.replace(b"violation", b"clear"), submission=uuid4(), expected_version=2
            )
        with self.assertRaises(ValueError):
            replace(self.store, pin="0" * 64)
        self.assertEqual(len(self.store.read()), 2)

    def test_missing_cutoff_cannot_create_a_review(self) -> None:
        receipt = json.loads(self.note)
        receipt.update(after=13, current=None)
        with self.assertRaises(ValueError):
            self.store.append(json.dumps(receipt).encode(), submission=uuid4(), expected_version=0)
        self.assertEqual(self.store.read(), ())

    def test_concurrent_submissions(self) -> None:
        def submit(n: int) -> bool:
            try:
                self.store.append(
                    sample_note(self.store.packet, f"note {n}"),
                    submission=uuid4(),
                    expected_version=0,
                )
            except VersionConflict:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sum(workers.map(submit, range(2))), 1)
        self.assertEqual(len(self.store.read()), 1)

    def test_corrupted_receipt_blocks_next_append(self) -> None:
        self.store.append(self.note, submission=uuid4(), expected_version=0)
        with psycopg.connect(self.owner) as db:
            db.execute(
                "UPDATE vitryc_private.reviews SET receipt=%s WHERE project_id=%s",
                (b"{}", self.store.project),
            )
        with self.assertRaises(ValueError):
            self.store.read()
        with self.assertRaises(ValueError):
            self.store.append(self.note, submission=uuid4(), expected_version=1)

    def test_projection_failure_is_atomic(self) -> None:
        with psycopg.connect(self.owner) as db:
            db.execute(
                "ALTER TABLE vitryc_sync.review_versions ADD CONSTRAINT fail CHECK(false) NOT VALID"
            )
        try:
            with self.assertRaises(psycopg.errors.CheckViolation):
                self.store.append(self.note, submission=uuid4(), expected_version=0)
        finally:
            with psycopg.connect(self.owner) as db:
                db.execute("ALTER TABLE vitryc_sync.review_versions DROP CONSTRAINT fail")
        self.assertEqual(self.store.read(), ())


if __name__ == "__main__":
    unittest.main()
