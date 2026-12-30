"""Local-first SQLite persistence for Vitryc execution traces, spans, and forks."""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator

from vitryc.execution_models import (
    RunRecord,
    SpanRecord,
    _canonical,
    _from_json,
    _json_or_none,
    _utc_now,
)

SCHEMA_VERSION = 2

_MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            status TEXT NOT NULL,
            parent_run_id TEXT REFERENCES runs(id),
            forked_from_span_id TEXT,
            overrides_json TEXT NOT NULL DEFAULT '{}',
            evidence_status TEXT,
            evidence_json TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            started_at TEXT NOT NULL,
            finished_at TEXT,
            latency_ms REAL NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            decision_json TEXT
        );

        CREATE TABLE IF NOT EXISTS spans (
            id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
            seq INTEGER NOT NULL,
            parent_id TEXT,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            effect TEXT NOT NULL DEFAULT 'read',
            status TEXT NOT NULL DEFAULT 'ok',
            model TEXT,
            input_json TEXT,
            output_json TEXT,
            context_json TEXT,
            error TEXT,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            latency_ms REAL NOT NULL DEFAULT 0,
            replayed_from_span_id TEXT,
            overridden INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE (run_id, seq)
        );

        CREATE INDEX IF NOT EXISTS idx_spans_run_seq ON spans(run_id, seq);
        CREATE INDEX IF NOT EXISTS idx_runs_parent ON runs(parent_run_id);
        """,
    ),
    (
        2,
        """
        ALTER TABLE runs ADD COLUMN mode TEXT NOT NULL DEFAULT 'recorded';
        """,
    ),
]


class ExecutionStore:
    """Local-first SQLite store for agent execution traces, spans, and forks."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._memory_conn: sqlite3.Connection | None = None
        self._memory_lock = threading.RLock()  # Threads share the one in-memory connection.
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def close(self) -> None:
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

    def _connect(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
                self._memory_conn.execute("PRAGMA foreign_keys = ON")
            return self._memory_conn
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        if self.path == ":memory:":
            with self._memory_lock, self._connect() as conn:
                yield conn
            return
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _migrate(self) -> None:
        with self._tx() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            current = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for version, sql in _MIGRATIONS:
                if version not in current:
                    conn.executescript(sql)
                    conn.execute(
                        "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, _utc_now()),
                    )

    def schema_version(self) -> int:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations"
            ).fetchone()
            return int(row["v"])

    def save_run(self, run: RunRecord) -> None:
        ordered_spans = sorted(run.spans, key=lambda s: s.seq)
        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    id, name, mode, status, parent_run_id, forked_from_span_id,
                    overrides_json, evidence_status, evidence_json, metadata_json,
                    started_at, finished_at, latency_ms, input_tokens, output_tokens, decision_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    mode=excluded.mode,
                    status=excluded.status,
                    name=excluded.name,
                    evidence_status=excluded.evidence_status,
                    evidence_json=excluded.evidence_json,
                    metadata_json=excluded.metadata_json,
                    finished_at=excluded.finished_at,
                    latency_ms=excluded.latency_ms,
                    input_tokens=excluded.input_tokens,
                    output_tokens=excluded.output_tokens,
                    decision_json=excluded.decision_json
                """,
                (
                    run.id,
                    run.name,
                    run.mode,
                    run.status,
                    run.parent_run_id,
                    run.forked_from_span_id,
                    _canonical(run.overrides),
                    run.evidence_status,
                    _json_or_none(run.evidence),
                    _canonical(run.metadata),
                    run.started_at,
                    run.finished_at,
                    run.latency_ms,
                    run.input_tokens,
                    run.output_tokens,
                    _json_or_none(run.decision),
                ),
            )
            for span in ordered_spans:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO spans (
                        id, run_id, seq, parent_id, name, kind, effect, status,
                        model, input_json, output_json, context_json, error,
                        input_tokens, output_tokens, latency_ms,
                        replayed_from_span_id, overridden, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        span.id,
                        span.run_id,
                        span.seq,
                        span.parent_id,
                        span.name,
                        span.kind,
                        span.effect,
                        span.status,
                        span.model,
                        _json_or_none(span.input),
                        _json_or_none(span.output),
                        _json_or_none(span.context),
                        span.error,
                        span.input_tokens,
                        span.output_tokens,
                        span.latency_ms,
                        span.replayed_from_span_id,
                        1 if span.overridden else 0,
                        span.created_at,
                    ),
                )

    def get_run(self, run_id: str) -> RunRecord | None:
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            span_rows = conn.execute(
                "SELECT * FROM spans WHERE run_id = ? ORDER BY seq ASC", (run_id,)
            ).fetchall()
        spans = [
            SpanRecord(
                id=s["id"],
                run_id=s["run_id"],
                seq=int(s["seq"]),
                parent_id=s["parent_id"],
                name=s["name"],
                kind=s["kind"],
                effect=s["effect"],
                status=s["status"],
                model=s["model"],
                input=_from_json(s["input_json"]),
                output=_from_json(s["output_json"]),
                context=_from_json(s["context_json"]),
                error=s["error"],
                input_tokens=int(s["input_tokens"]),
                output_tokens=int(s["output_tokens"]),
                latency_ms=float(s["latency_ms"]),
                replayed_from_span_id=s["replayed_from_span_id"],
                overridden=bool(s["overridden"]),
                created_at=s["created_at"],
            )
            for s in span_rows
        ]
        return RunRecord(
            id=row["id"],
            name=row["name"],
            mode=row["mode"] if "mode" in row.keys() else "recorded",
            status=row["status"],
            parent_run_id=row["parent_run_id"],
            forked_from_span_id=row["forked_from_span_id"],
            overrides=json.loads(row["overrides_json"]),
            evidence_status=row["evidence_status"],
            evidence=_from_json(row["evidence_json"]),
            metadata=json.loads(row["metadata_json"]),
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            latency_ms=float(row["latency_ms"]),
            input_tokens=int(row["input_tokens"]),
            output_tokens=int(row["output_tokens"]),
            decision=_from_json(row["decision_json"]),
            spans=spans,
        )

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                """
                SELECT r.*, (SELECT COUNT(*) FROM spans s WHERE s.run_id = r.id) AS span_count
                FROM runs r
                ORDER BY r.started_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "mode": r["mode"] if "mode" in r.keys() else "recorded",
                "status": r["status"],
                "parent_run_id": r["parent_run_id"],
                "forked_from_span_id": r["forked_from_span_id"],
                "evidence_status": r["evidence_status"],
                "started_at": r["started_at"],
                "finished_at": r["finished_at"],
                "latency_ms": round(float(r["latency_ms"]), 3),
                "input_tokens": int(r["input_tokens"]),
                "output_tokens": int(r["output_tokens"]),
                "decision": _from_json(r["decision_json"]),
                "span_count": int(r["span_count"]),
            }
            for r in rows
        ]
