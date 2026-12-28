"""Private PostgreSQL review notes. Host supplies authorized scope and regenerated packet."""

from dataclasses import dataclass, field
from uuid import UUID

import psycopg

from vitryc import VersionConflict
from vitryc.playback import Packet, Review

from . import MAX_OBSERVATIONS


@dataclass(frozen=True)
class Entry:
    version: int
    submission: UUID
    review: Review = field(repr=False)


@dataclass(frozen=True)
class ReviewStream:
    """Never construct with an end-user-provided packet or Electric's latest version."""

    dsn: str = field(repr=False)
    project: UUID
    stream: UUID
    packet: Packet = field(repr=False)
    pin: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.project, UUID) or not isinstance(self.stream, UUID):
            raise TypeError("Expected host-selected UUIDs")
        if self.pin != self.packet.pin:
            raise ValueError("Unexpected playback pin")

    def _read(self, db: psycopg.Connection[tuple[object, ...]]) -> tuple[Entry, ...]:
        rows = db.execute(
            """SELECT version, submission_id, packet_pin, receipt
            FROM vitryc_private.reviews WHERE project_id=%s AND stream_id=%s ORDER BY version""",
            (self.project, self.stream),
        )
        entries = []
        for i, (version, submission, pin, receipt) in enumerate(rows, 1):
            if (
                version != i
                or pin != self.pin
                or not isinstance(receipt, bytes)
                or not isinstance(submission, UUID)
            ):
                raise ValueError("Invalid review history or changed packet")
            entries.append(Entry(i, submission, self.packet.verify_review(receipt, pin=self.pin)))
        return tuple(entries)

    def read(self) -> tuple[Entry, ...]:
        with psycopg.connect(self.dsn) as db:
            return self._read(db)

    def append(self, receipt: bytes, *, submission: UUID, expected_version: int) -> Entry:
        """A replay with the same submission ID, semantic payload and original version is idempotent."""
        if type(expected_version) is not int or not 0 <= expected_version < MAX_OBSERVATIONS:
            raise ValueError("Invalid review version")
        if not isinstance(submission, UUID):
            raise TypeError("Expected a submission UUID")
        review = self.packet.verify_review(receipt, pin=self.pin)
        with psycopg.connect(self.dsn) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            db.execute("SET LOCAL synchronous_commit = on")
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"review:{self.project}:{self.stream}",),
            )
            prior = self._read(db)
            for entry in prior:
                if entry.submission == submission:
                    if entry.version == expected_version + 1 and entry.review == review:
                        return entry
                    raise VersionConflict("Submission ID was already used")
            if len(prior) != expected_version:
                raise VersionConflict("Stale review history")
            version = expected_version + 1
            db.execute(
                """INSERT INTO vitryc_private.reviews
                (project_id,stream_id,version,submission_id,packet_pin,receipt) VALUES(%s,%s,%s,%s,%s,%s)""",
                (self.project, self.stream, version, submission, self.pin, receipt),
            )
        return Entry(version, submission, review)
