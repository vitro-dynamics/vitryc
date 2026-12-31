"""Unified Postgres-first persistence for Vitryc execution traces, spans, and forks.

Preferred backend: PostgreSQL 17 (local Docker Postgres + Electric Sync, or any
deployed Postgres such as Neon, Supabase, Northflank, AWS RDS, or standalone Postgres).
Automatically activates whenever a ``postgresql://`` / ``postgres://`` URL is passed or
present in ``VITRYC_DATABASE_URL`` / ``VITRYC_STUDIO_DSN`` / ``DATABASE_URL``.

Zero-dependency fallback: ``:memory:`` (or a local ``.sqlite3`` path) stays available
for offline unit tests and zero-dep SDK runs when no Postgres URL is configured.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Iterator
from urllib.parse import urlparse, urlunparse
from uuid import UUID

from vitryc.execution_models import (
    RunRecord,
    SpanRecord,
    _canonical,
    _from_json,
    _json_or_none,
    _utc_now,
)

SCHEMA_VERSION = 3
DEFAULT_PROJECT_ID = "00000000-0000-0000-0000-000000000000"


def is_postgres_dsn(value: str | Path | None) -> bool:
    if not isinstance(value, str):
        return False
    low = value.strip().lower()
    return low.startswith("postgresql://") or low.startswith("postgres://")


def redact_dsn(dsn: str) -> str:
    """Return a display-safe target string with any database password redacted."""
    if not is_postgres_dsn(dsn):
        return dsn
    parsed = urlparse(dsn)
    netloc = parsed.hostname or "localhost"
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    if parsed.username:
        auth = f"{parsed.username}:***" if parsed.password is not None else parsed.username
        netloc = f"{auth}@{netloc}"
    return urlunparse((parsed.scheme, netloc, parsed.path or "", "", "", ""))


def _normalize_project_uuid(project_id: str | None) -> str:
    raw = (project_id or os.getenv("VITRYC_PROJECT_ID") or DEFAULT_PROJECT_ID).strip()
    try:
        return str(UUID(raw))
    except ValueError:
        return DEFAULT_PROJECT_ID


def _iso_or_none(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val)


def _decode_json_field(val: Any, *, already_decoded: bool = False) -> Any:
    if val is None or already_decoded:
        return val
    if isinstance(val, str):
        return _from_json(val)
    return val


def test_postgres_connection(dsn: str, *, timeout: float = 5.0) -> dict[str, Any]:
    """Run a read-only ``SELECT 1`` + version check against a PostgreSQL URL."""
    if not is_postgres_dsn(dsn):
        raise ValueError("Expected a postgresql:// or postgres:// connection URL")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError(
            "PostgreSQL driver 'psycopg' is not installed. Run inside Docker (`make up`) or install `vitryc[studio]`."
        ) from exc

    t0 = time.monotonic()
    with psycopg.connect(dsn, connect_timeout=max(1, int(timeout))) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('server_version'), current_setting('wal_level')")
            row = cur.fetchone()
    latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
    return {
        "ok": True,
        "backend": "postgres",
        "target_redacted": redact_dsn(dsn),
        "database": str(row[0]) if row else "",
        "server_version": str(row[1]) if row else "",
        "wal_level": str(row[2]) if row else "",
        "electric_ready": bool(row and str(row[2]) == "logical"),
        "latency_ms": latency_ms,
    }


_PG_SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS vitryc_sync;

CREATE TABLE IF NOT EXISTS vitryc_sync.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS vitryc_sync.runs (
    id text PRIMARY KEY,
    project_id uuid NOT NULL,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 512),
    mode text NOT NULL DEFAULT 'recorded',
    status text NOT NULL CHECK (status IN ('running', 'ok', 'error', 'blocked')),
    parent_run_id text REFERENCES vitryc_sync.runs(id),
    forked_from_span_id text,
    overrides_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    evidence_status text CHECK (evidence_status IS NULL OR evidence_status IN ('clear', 'unknown', 'violation')),
    evidence_json jsonb,
    metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    decision_json jsonb,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    latency_ms double precision NOT NULL DEFAULT 0,
    input_tokens bigint NOT NULL DEFAULT 0,
    output_tokens bigint NOT NULL DEFAULT 0
);

ALTER TABLE vitryc_sync.runs
    ADD COLUMN IF NOT EXISTS mode text NOT NULL DEFAULT 'recorded';

ALTER TABLE vitryc_sync.runs
    ADD COLUMN IF NOT EXISTS organization_id text NOT NULL DEFAULT 'default';

CREATE TABLE IF NOT EXISTS vitryc_sync.spans (
    id text PRIMARY KEY,
    project_id uuid NOT NULL,
    organization_id text NOT NULL DEFAULT 'default',
    run_id text NOT NULL REFERENCES vitryc_sync.runs(id) ON DELETE CASCADE,
    seq integer NOT NULL CHECK (seq >= 0),
    parent_id text,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 512),
    kind text NOT NULL CHECK (kind IN ('agent', 'model', 'tool', 'retrieval', 'evidence', 'custom')),
    effect text NOT NULL DEFAULT 'read' CHECK (effect IN ('read', 'write', 'external', 'unknown')),
    status text NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'error', 'blocked', 'replayed')),
    model text,
    input_json jsonb,
    output_json jsonb,
    context_json jsonb,
    error text,
    input_tokens bigint NOT NULL DEFAULT 0,
    output_tokens bigint NOT NULL DEFAULT 0,
    latency_ms double precision NOT NULL DEFAULT 0,
    replayed_from_span_id text,
    overridden boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (run_id, seq)
);

ALTER TABLE vitryc_sync.spans
    ADD COLUMN IF NOT EXISTS organization_id text NOT NULL DEFAULT 'default';

CREATE INDEX IF NOT EXISTS idx_vitryc_runs_project ON vitryc_sync.runs(project_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vitryc_runs_org ON vitryc_sync.runs(organization_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vitryc_spans_run ON vitryc_sync.spans(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_vitryc_spans_org ON vitryc_sync.spans(organization_id, run_id);

-- Multi-tenant Row-Level Security (tenant isolation on shared Cloud Postgres 17).
ALTER TABLE vitryc_sync.runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.spans ENABLE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.runs FORCE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.spans FORCE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'vitryc_sync' AND tablename = 'runs' AND policyname = 'vitryc_runs_org_isolation'
    ) THEN
        CREATE POLICY vitryc_runs_org_isolation ON vitryc_sync.runs
            USING (organization_id = COALESCE(NULLIF(current_setting('app.org_id', true), ''), 'default'))
            WITH CHECK (organization_id = COALESCE(NULLIF(current_setting('app.org_id', true), ''), 'default'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'vitryc_sync' AND tablename = 'spans' AND policyname = 'vitryc_spans_org_isolation'
    ) THEN
        CREATE POLICY vitryc_spans_org_isolation ON vitryc_sync.spans
            USING (organization_id = COALESCE(NULLIF(current_setting('app.org_id', true), ''), 'default'))
            WITH CHECK (organization_id = COALESCE(NULLIF(current_setting('app.org_id', true), ''), 'default'));
    END IF;
END $$;

INSERT INTO vitryc_sync.schema_migrations(version) VALUES (1), (2), (3) ON CONFLICT DO NOTHING;
"""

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
    (
        3,
        """
        ALTER TABLE runs ADD COLUMN organization_id TEXT NOT NULL DEFAULT 'default';
        ALTER TABLE spans ADD COLUMN organization_id TEXT NOT NULL DEFAULT 'default';
        CREATE INDEX IF NOT EXISTS idx_runs_org ON runs(organization_id, started_at DESC);
        """,
    ),
]


_MIGRATE_LOCK = threading.Lock()


class ExecutionStore:
    """Unified Postgres-first execution store (with zero-dep ``:memory:``/SQLite fallback).

    Pass a PostgreSQL connection URL (``postgresql://...``) for Docker Postgres 17 +
    Electric Sync or any managed Postgres (Neon, Supabase, Northflank, RDS), or call
    ``ExecutionStore.from_env()`` to pick up ``VITRYC_DATABASE_URL`` / ``VITRYC_STUDIO_DSN`` /
    ``DATABASE_URL`` automatically. Zero-arg ``ExecutionStore()`` defaults to ``":memory:"``
    so unit tests remain isolated and zero-dependency.
    """

    @classmethod
    def from_env(
        cls,
        *,
        fallback: str | Path = ":memory:",
        project_id: str | None = None,
        organization_id: str | None = None,
    ) -> ExecutionStore:
        """Open Postgres from VITRYC_DATABASE_URL / VITRYC_STUDIO_DSN / DATABASE_URL, or fallback."""
        env_dsn = (
            os.getenv("VITRYC_DATABASE_URL")
            or os.getenv("VITRYC_STUDIO_DSN")
            or os.getenv("DATABASE_URL")
        )
        target = env_dsn.strip() if env_dsn and env_dsn.strip() else fallback
        return cls(target, project_id=project_id, organization_id=organization_id)

    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        project_id: str | None = None,
        organization_id: str | None = None,
        alias_organization_ids: list[str] | None = None,
    ) -> None:
        resolved = str(path)

        self.path = resolved
        self.project_id = _normalize_project_uuid(project_id)
        self.organization_id = (organization_id or "default").strip() or "default"
        aliases: list[str] = [self.organization_id]
        for alias in alias_organization_ids or []:
            cleaned = str(alias).strip()
            if cleaned and cleaned not in aliases:
                aliases.append(cleaned)
        self.read_organization_ids = tuple(aliases)
        self.backend = "postgres" if is_postgres_dsn(resolved) else "sqlite"
        self._memory_conn: sqlite3.Connection | None = None
        self._memory_lock = threading.RLock()  # Threads share the one in-memory connection.
        self._pg_conn: Any = None
        self._pg_lock = threading.RLock()

        if self.backend == "sqlite" and self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def safe_target(self) -> str:
        return redact_dsn(self.path)

    def info(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "target_redacted": self.safe_target(),
            "schema_version": self.schema_version(),
            "project_id": self.project_id,
            "run_count": self.count_runs(),
        }

    def close(self) -> None:
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None
        if self._pg_conn is not None:
            try:
                self._pg_conn.close()
            finally:
                self._pg_conn = None

    def _connect_pg(self) -> Any:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL driver 'psycopg' is required for postgresql:// stores. "
                "Run inside Docker (`make up`) or install `vitryc[studio]`."
            ) from exc
        if self._pg_conn is None or self._pg_conn.closed:
            self._pg_conn = psycopg.connect(self.path, row_factory=dict_row, connect_timeout=10)
        return self._pg_conn

    @contextmanager
    def _pg_tx(self, *, set_rls: bool = True, org_id: str | None = None) -> Iterator[Any]:
        scope = (org_id or self.organization_id).strip() or "default"
        with self._pg_lock:
            conn = self._connect_pg()
            with conn.transaction():
                if set_rls:
                    conn.execute("SELECT set_config('app.org_id', %s, true)", (scope,))
                yield conn

    def _connect(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
                self._memory_conn.execute("PRAGMA foreign_keys = ON")
            return self._memory_conn
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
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
        if self.backend == "postgres":
            with self._pg_tx(set_rls=False) as conn:
                conn.execute(_PG_SCHEMA_SQL)
            return
        with _MIGRATE_LOCK, self._tx() as conn:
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
                    if version == 2:
                        cols = {r["name"] for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
                        if "mode" not in cols:
                            conn.execute(sql.strip())
                    elif version == 3:
                        rcols = {r["name"] for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
                        if "organization_id" not in rcols:
                            conn.execute(
                                "ALTER TABLE runs ADD COLUMN organization_id TEXT NOT NULL DEFAULT 'default'"
                            )
                        scols = {r["name"] for r in conn.execute("PRAGMA table_info(spans)").fetchall()}
                        if "organization_id" not in scols:
                            conn.execute(
                                "ALTER TABLE spans ADD COLUMN organization_id TEXT NOT NULL DEFAULT 'default'"
                            )
                        conn.execute(
                            "CREATE INDEX IF NOT EXISTS idx_runs_org ON runs(organization_id, started_at DESC)"
                        )
                    else:
                        conn.executescript(sql)
                    conn.execute(
                        "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, _utc_now()),
                    )

    def schema_version(self) -> int:
        if self.backend == "postgres":
            with self._pg_tx() as conn:
                row = conn.execute(
                    "SELECT COALESCE(MAX(version), 0) AS v FROM vitryc_sync.schema_migrations"
                ).fetchone()
                return int(row["v"]) if row else 0
        with self._tx() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations"
            ).fetchone()
            return int(row["v"])

    def count_runs(self) -> int:
        if self.backend == "postgres":
            total = 0
            for scope_id in self.read_organization_ids:
                with self._pg_tx(org_id=scope_id) as conn:
                    row = conn.execute(
                        "SELECT COUNT(*) AS c FROM vitryc_sync.runs WHERE organization_id = %s",
                        (scope_id,),
                    ).fetchone()
                    total += int(row["c"]) if row else 0
            return total
        placeholders = ",".join("?" for _ in self.read_organization_ids)
        with self._tx() as conn:
            row = conn.execute(
                f"SELECT COUNT(*) AS c FROM runs WHERE organization_id IN ({placeholders})",
                tuple(self.read_organization_ids),
            ).fetchone()
            return int(row["c"]) if row else 0

    def prune_runs(self, retention_days: int) -> int:
        """Delete runs (and cascading spans) for this organization older than ``retention_days``."""
        days = max(1, int(retention_days))
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        if self.backend == "postgres":
            with self._pg_tx() as conn:
                cur = conn.execute(
                    """
                    DELETE FROM vitryc_sync.runs
                    WHERE organization_id = %s AND started_at < %s::timestamptz
                    """,
                    (self.organization_id, cutoff),
                )
                return int(cur.rowcount or 0)
        with self._tx() as conn:
            cur = conn.execute(
                "DELETE FROM runs WHERE organization_id = ? AND started_at < ?",
                (self.organization_id, cutoff),
            )
            return int(cur.rowcount or 0)

    def delete_run(self, run_id: str, *, include_forks: bool = True) -> int:
        """Delete a single run (and optionally its descendant forks) within this organization scope."""
        deleted = 0
        if self.backend == "postgres":
            for scope_id in self.read_organization_ids:
                with self._pg_tx(org_id=scope_id) as conn:
                    exists = conn.execute(
                        "SELECT id FROM vitryc_sync.runs WHERE id = %s AND organization_id = %s",
                        (run_id, scope_id),
                    ).fetchone()
                    if not exists:
                        continue
                    if include_forks:
                        rows = conn.execute(
                            """
                            WITH RECURSIVE tree AS (
                                SELECT id, 0 AS depth FROM vitryc_sync.runs
                                WHERE id = %s AND organization_id = %s
                                UNION ALL
                                SELECT r.id, t.depth + 1 FROM vitryc_sync.runs r
                                JOIN tree t ON r.parent_run_id = t.id
                                WHERE r.organization_id = %s
                            )
                            SELECT id FROM tree ORDER BY depth DESC
                            """,
                            (run_id, scope_id, scope_id),
                        ).fetchall()
                        for row in rows:
                            cur = conn.execute(
                                "DELETE FROM vitryc_sync.runs WHERE id = %s AND organization_id = %s",
                                (row["id"], scope_id),
                            )
                            deleted += int(cur.rowcount or 0)
                    else:
                        conn.execute(
                            "UPDATE vitryc_sync.runs SET parent_run_id = NULL WHERE parent_run_id = %s AND organization_id = %s",
                            (run_id, scope_id),
                        )
                        cur = conn.execute(
                            "DELETE FROM vitryc_sync.runs WHERE id = %s AND organization_id = %s",
                            (run_id, scope_id),
                        )
                        deleted += int(cur.rowcount or 0)
                    if deleted > 0:
                        break
            return deleted

        org_ids = list(self.read_organization_ids)
        placeholders = ",".join("?" for _ in org_ids)
        with self._tx() as conn:
            if include_forks:
                rows = conn.execute(
                    f"""
                    WITH RECURSIVE tree AS (
                        SELECT id, 0 AS depth FROM runs
                        WHERE id = ? AND organization_id IN ({placeholders})
                        UNION ALL
                        SELECT r.id, t.depth + 1 FROM runs r
                        JOIN tree t ON r.parent_run_id = t.id
                        WHERE r.organization_id IN ({placeholders})
                    )
                    SELECT id FROM tree ORDER BY depth DESC
                    """,
                    (run_id, *org_ids, *org_ids),
                ).fetchall()
                for row in rows:
                    conn.execute("DELETE FROM spans WHERE run_id = ?", (row["id"],))
                    cur = conn.execute(
                        f"DELETE FROM runs WHERE id = ? AND organization_id IN ({placeholders})",
                        (row["id"], *org_ids),
                    )
                    deleted += int(cur.rowcount or 0)
            else:
                conn.execute(
                    f"UPDATE runs SET parent_run_id = NULL WHERE parent_run_id = ? AND organization_id IN ({placeholders})",
                    (run_id, *org_ids),
                )
                conn.execute("DELETE FROM spans WHERE run_id = ?", (run_id,))
                cur = conn.execute(
                    f"DELETE FROM runs WHERE id = ? AND organization_id IN ({placeholders})",
                    (run_id, *org_ids),
                )
                deleted += int(cur.rowcount or 0)
        return deleted

    def delete_forks(self, parent_run_id: str) -> int:
        """Delete all descendant forks of ``parent_run_id`` while preserving the original recorded run."""
        deleted = 0
        if self.backend == "postgres":
            for scope_id in self.read_organization_ids:
                with self._pg_tx(org_id=scope_id) as conn:
                    rows = conn.execute(
                        """
                        WITH RECURSIVE tree AS (
                            SELECT id, 1 AS depth FROM vitryc_sync.runs
                            WHERE parent_run_id = %s AND organization_id = %s
                            UNION ALL
                            SELECT r.id, t.depth + 1 FROM vitryc_sync.runs r
                            JOIN tree t ON r.parent_run_id = t.id
                            WHERE r.organization_id = %s
                        )
                        SELECT id FROM tree ORDER BY depth DESC
                        """,
                        (parent_run_id, scope_id, scope_id),
                    ).fetchall()
                    for row in rows:
                        cur = conn.execute(
                            "DELETE FROM vitryc_sync.runs WHERE id = %s AND organization_id = %s",
                            (row["id"], scope_id),
                        )
                        deleted += int(cur.rowcount or 0)
            return deleted

        org_ids = list(self.read_organization_ids)
        placeholders = ",".join("?" for _ in org_ids)
        with self._tx() as conn:
            rows = conn.execute(
                f"""
                WITH RECURSIVE tree AS (
                    SELECT id, 1 AS depth FROM runs
                    WHERE parent_run_id = ? AND organization_id IN ({placeholders})
                    UNION ALL
                    SELECT r.id, t.depth + 1 FROM runs r
                    JOIN tree t ON r.parent_run_id = t.id
                    WHERE r.organization_id IN ({placeholders})
                )
                SELECT id FROM tree ORDER BY depth DESC
                """,
                (parent_run_id, *org_ids, *org_ids),
            ).fetchall()
            for row in rows:
                conn.execute("DELETE FROM spans WHERE run_id = ?", (row["id"],))
                cur = conn.execute(
                    f"DELETE FROM runs WHERE id = ? AND organization_id IN ({placeholders})",
                    (row["id"], *org_ids),
                )
                deleted += int(cur.rowcount or 0)
        return deleted

    def save_run(self, run: RunRecord) -> None:
        ordered_spans = sorted(run.spans, key=lambda s: s.seq)
        if self.backend == "postgres":
            with self._pg_tx() as conn:
                conn.execute(
                    """
                    INSERT INTO vitryc_sync.runs (
                        id, project_id, organization_id, name, mode, status, parent_run_id, forked_from_span_id,
                        overrides_json, evidence_status, evidence_json, metadata_json,
                        started_at, finished_at, latency_ms, input_tokens, output_tokens, decision_json
                    ) VALUES (
                        %s, %s::uuid, %s, %s, %s, %s, %s, %s,
                        %s::jsonb, %s, %s::jsonb, %s::jsonb,
                        %s::timestamptz, %s::timestamptz, %s, %s, %s, %s::jsonb
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        mode = EXCLUDED.mode,
                        status = EXCLUDED.status,
                        name = EXCLUDED.name,
                        evidence_status = EXCLUDED.evidence_status,
                        evidence_json = EXCLUDED.evidence_json,
                        metadata_json = EXCLUDED.metadata_json,
                        finished_at = EXCLUDED.finished_at,
                        latency_ms = EXCLUDED.latency_ms,
                        input_tokens = EXCLUDED.input_tokens,
                        output_tokens = EXCLUDED.output_tokens,
                        decision_json = EXCLUDED.decision_json
                    """,
                    (
                        run.id,
                        self.project_id,
                        self.organization_id,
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
                        INSERT INTO vitryc_sync.spans (
                            id, project_id, organization_id, run_id, seq, parent_id, name, kind, effect, status,
                            model, input_json, output_json, context_json, error,
                            input_tokens, output_tokens, latency_ms,
                            replayed_from_span_id, overridden, created_at
                        ) VALUES (
                            %s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s::jsonb, %s::jsonb, %s::jsonb, %s,
                            %s, %s, %s,
                            %s, %s, %s::timestamptz
                        )
                        ON CONFLICT (id) DO UPDATE SET
                            seq = EXCLUDED.seq,
                            status = EXCLUDED.status,
                            output_json = EXCLUDED.output_json,
                            error = EXCLUDED.error,
                            latency_ms = EXCLUDED.latency_ms,
                            overridden = EXCLUDED.overridden
                        """,
                        (
                            span.id,
                            self.project_id,
                            self.organization_id,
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
                            bool(span.overridden),
                            span.created_at,
                        ),
                    )
            return

        with self._tx() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    id, organization_id, name, mode, status, parent_run_id, forked_from_span_id,
                    overrides_json, evidence_status, evidence_json, metadata_json,
                    started_at, finished_at, latency_ms, input_tokens, output_tokens, decision_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    self.organization_id,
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
                        id, organization_id, run_id, seq, parent_id, name, kind, effect, status,
                        model, input_json, output_json, context_json, error,
                        input_tokens, output_tokens, latency_ms,
                        replayed_from_span_id, overridden, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        span.id,
                        self.organization_id,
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
        row: Any = None
        span_rows: list[Any] = []
        if self.backend == "postgres":
            for scope_id in self.read_organization_ids:
                with self._pg_tx(org_id=scope_id) as conn:
                    found = conn.execute(
                        "SELECT * FROM vitryc_sync.runs WHERE id = %s AND organization_id = %s",
                        (run_id, scope_id),
                    ).fetchone()
                    if found is not None:
                        row = found
                        span_rows = conn.execute(
                            "SELECT * FROM vitryc_sync.spans WHERE run_id = %s AND organization_id = %s ORDER BY seq ASC",
                            (run_id, scope_id),
                        ).fetchall()
                        break
            if row is None:
                return None
        else:
            org_ids = list(self.read_organization_ids)
            placeholders = ",".join("?" for _ in org_ids)
            with self._tx() as conn:
                row = conn.execute(
                    f"SELECT * FROM runs WHERE id = ? AND organization_id IN ({placeholders})",
                    (run_id, *org_ids),
                ).fetchone()
                if row is None:
                    return None
                span_rows = conn.execute(
                    f"SELECT * FROM spans WHERE run_id = ? AND organization_id IN ({placeholders}) ORDER BY seq ASC",
                    (run_id, *org_ids),
                ).fetchall()

        is_pg = self.backend == "postgres"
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
                input=_decode_json_field(s["input_json"], already_decoded=is_pg),
                output=_decode_json_field(s["output_json"], already_decoded=is_pg),
                context=_decode_json_field(s["context_json"], already_decoded=is_pg),
                error=s["error"],
                input_tokens=int(s["input_tokens"]),
                output_tokens=int(s["output_tokens"]),
                latency_ms=float(s["latency_ms"]),
                replayed_from_span_id=s["replayed_from_span_id"],
                overridden=bool(s["overridden"]),
                created_at=_iso_or_none(s["created_at"]) or _utc_now(),
            )
            for s in span_rows
        ]
        overrides_val = _decode_json_field(row["overrides_json"], already_decoded=is_pg)
        metadata_val = _decode_json_field(row["metadata_json"], already_decoded=is_pg)
        return RunRecord(
            id=row["id"],
            name=row["name"],
            mode=row["mode"] if "mode" in row.keys() and row["mode"] else "recorded",
            status=row["status"],
            parent_run_id=row["parent_run_id"],
            forked_from_span_id=row["forked_from_span_id"],
            overrides=overrides_val if isinstance(overrides_val, dict) else {},
            evidence_status=row["evidence_status"],
            evidence=_decode_json_field(row["evidence_json"], already_decoded=is_pg),
            metadata=metadata_val if isinstance(metadata_val, dict) else {},
            started_at=_iso_or_none(row["started_at"]) or _utc_now(),
            finished_at=_iso_or_none(row["finished_at"]),
            latency_ms=float(row["latency_ms"]),
            input_tokens=int(row["input_tokens"]),
            output_tokens=int(row["output_tokens"]),
            decision=_decode_json_field(row["decision_json"], already_decoded=is_pg),
            spans=spans,
        )

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        rows: list[Any] = []
        if self.backend == "postgres":
            seen: set[str] = set()
            for scope_id in self.read_organization_ids:
                with self._pg_tx(org_id=scope_id) as conn:
                    part = conn.execute(
                        """
                        SELECT r.*, (SELECT COUNT(*) FROM vitryc_sync.spans s WHERE s.run_id = r.id) AS span_count
                        FROM vitryc_sync.runs r
                        WHERE r.organization_id = %s
                        ORDER BY r.started_at DESC
                        LIMIT %s
                        """,
                        (scope_id, limit),
                    ).fetchall()
                    for item in part:
                        rid = str(item["id"])
                        if rid not in seen:
                            seen.add(rid)
                            rows.append(item)
            rows.sort(key=lambda r: _iso_or_none(r["started_at"]) or "", reverse=True)
            rows = rows[:limit]
        else:
            org_ids = list(self.read_organization_ids)
            placeholders = ",".join("?" for _ in org_ids)
            with self._tx() as conn:
                rows = conn.execute(
                    f"""
                    SELECT r.*, (SELECT COUNT(*) FROM spans s WHERE s.run_id = r.id) AS span_count
                    FROM runs r
                    WHERE r.organization_id IN ({placeholders})
                    ORDER BY r.started_at DESC
                    LIMIT ?
                    """,
                    (*org_ids, limit),
                ).fetchall()
        is_pg = self.backend == "postgres"
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "mode": r["mode"] if "mode" in r.keys() and r["mode"] else "recorded",
                "status": r["status"],
                "parent_run_id": r["parent_run_id"],
                "forked_from_span_id": r["forked_from_span_id"],
                "evidence_status": r["evidence_status"],
                "started_at": _iso_or_none(r["started_at"]) or _utc_now(),
                "finished_at": _iso_or_none(r["finished_at"]),
                "latency_ms": round(float(r["latency_ms"]), 3),
                "input_tokens": int(r["input_tokens"]),
                "output_tokens": int(r["output_tokens"]),
                "decision": _decode_json_field(r["decision_json"], already_decoded=is_pg),
                "span_count": int(r["span_count"]),
            }
            for r in rows
        ]
