"""A runtime-only, trusted-writer adapter. Never reads or opens the SQLite journal."""

import json
from copy import deepcopy
from dataclasses import dataclass, field
from typing import cast
from uuid import UUID, uuid4

import psycopg

from vitryc.journal import archive
from vitryc.observation import runtime, runtime_journal
from vitryc.types import Document

from . import MAX_VERSIONS


@dataclass(frozen=True)
class Receipt:
    project_id: UUID
    stream_id: UUID
    run: str
    version: int
    created: bool


def _validate_scope(project_id: UUID, version: int, minimum: int, checkpoint: str) -> None:
    if not isinstance(checkpoint, str):
        raise TypeError("An independent checkpoint is required")
    if not isinstance(project_id, UUID):
        raise TypeError("Expected project UUID")
    if type(version) is not int or not minimum <= version <= MAX_VERSIONS:
        raise ValueError("Invalid runtime version")


@dataclass(frozen=True)
class RuntimeJournal:
    """Supply a trusted server-side DSN; each operation owns its transaction."""

    dsn: str = field(repr=False)

    def save(
        self, project_id: UUID, trace: Document, *, expected_version: int, checkpoint: str
    ) -> Receipt:
        _validate_scope(project_id, expected_version, 0, checkpoint)
        trace = deepcopy(trace)
        run = runtime.replay(trace, checkpoint=checkpoint)["run"]
        graph: Document = runtime_journal.project(trace)
        archive.validate_record(graph)
        data = json.dumps(graph, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(data) > 65536:
            raise ValueError("Archive bundles are limited to 64 KiB of compact JSON")

        with psycopg.connect(self.dsn) as db:
            # Row locks alone cannot serialize competing first appends. Read the
            # head in a separate statement *after* acquiring the per-run lock.
            db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            db.execute("SET LOCAL synchronous_commit = on")
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"{project_id}:{run}",),
            )
            row = db.execute(
                """SELECT version, stream_id, document FROM vitryc_private.runtime_graph
                   WHERE project_id = %s AND run_id = %s ORDER BY version DESC LIMIT 1""",
                (project_id, run),
            ).fetchone()
            current = row[0] if row else 0
            if current != expected_version:
                raise archive.VersionConflict(
                    f"Expected version {expected_version}, found {current}"
                )
            if row:
                stream = row[1]
                previous = archive.decode_record(run, row[2])
                runtime_journal.recover(previous)
                if data == row[2]:
                    return Receipt(project_id, stream, run, current, False)
                archive.check_append(previous, graph)
            else:
                stream = uuid4()
            db.execute(
                """INSERT INTO vitryc_private.runtime_graph
                   (project_id, run_id, stream_id, version, document) VALUES (%s,%s,%s,%s,%s)""",
                (project_id, run, stream, current + 1, data),
            )
            return Receipt(project_id, stream, run, current + 1, True)

    def load(self, project_id: UUID, run: str, version: int, *, checkpoint: str) -> Document:
        _validate_scope(project_id, version, 1, checkpoint)
        with psycopg.connect(self.dsn) as db:
            row = db.execute(
                """SELECT document FROM vitryc_private.runtime_graph
                   WHERE project_id = %s AND run_id = %s AND version = %s""",
                (project_id, run, version),
            ).fetchone()
        if row is None:
            raise ValueError("Unknown run or version")
        graph = archive.decode_record(run, row[0])
        return cast(Document, runtime_journal.recover(graph, checkpoint=checkpoint))
