"""Unified full-payload agent execution capture, SQLite persistence, and Fork & Replay.

Provides:
- ``ExecutionStore``: local-first SQLite store with versioned schema migrations
  and explicit execution modes (``recorded``, ``playback``, ``simulation``, ``reexecution``).
- ``TraceSession`` / ``trace()`` / ``tool()``: full-payload immutable span capture
  with monotonic span sequencing (safe for nested calls), ``read`` / ``write`` /
  ``external`` side-effect tagging, and optional redaction.
- ``fork_run()``: mid-execution Fork & Replay in a separate process that blocks tools not
  labelled ``read`` (see ``fork_guard`` for the limits), targets specific span occurrences
  unambiguously, and snapshots all inputs/outputs immutably.
- ``RunnerRegistry``: links recorded run names to executable Python agent callables
  so Studio can perform true downstream re-execution instead of static simulation.
"""

from __future__ import annotations

import builtins
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import wraps
import hashlib
import inspect
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable, Iterator, Literal
from uuid import uuid4

from vitryc import fork_guard
from vitryc.fork_guard import SideEffectBlocked

SpanKind = Literal["agent", "model", "tool", "retrieval", "evidence", "custom"]
# "unknown" is a step nobody labelled. A guarded fork blocks it like a write.
EffectKind = Literal["read", "write", "external", "unknown"]
EFFECTS = ("read", "write", "external", "unknown")
SpanStatus = Literal["ok", "error", "blocked", "replayed", "uncomputed"]
ExecutionMode = Literal["recorded", "playback", "simulation", "reexecution"]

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


class ReplayedStepError(RuntimeError):
    """Stands in for a recorded step error whose original exception type is not a builtin."""


def _replayed_error(name: str, message: str) -> Exception:
    """Rebuild a recorded ``Type: detail`` error so replay fails the way the original did."""
    kind, _, detail = message.partition(": ")
    if kind == SideEffectBlocked.__name__:
        return SideEffectBlocked(name, name)
    if kind == fork_guard.ForkUnavailable.__name__:
        return fork_guard.ForkUnavailable(detail)
    cls = getattr(builtins, kind, None)
    if isinstance(cls, type) and issubclass(cls, Exception):
        try:
            return cls(detail)
        except TypeError:  # e.g. UnicodeDecodeError needs structured arguments
            pass
    return ReplayedStepError(message)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _safe_snapshot(value: Any) -> Any:
    """Create a deep, immutable-from-caller snapshot safe for JSON storage."""
    try:
        copied = deepcopy(value)
    except Exception:
        copied = value
    try:
        return json.loads(json.dumps(copied, ensure_ascii=False, default=repr))
    except Exception:
        return repr(copied)


def _safe_mapping(value: dict[Any, Any]) -> dict[str, Any]:
    """JSON-safe copy with string keys, so saving a run can never fail on key types."""
    return {str(k): _safe_snapshot(v) for k, v in value.items()}


def _json_or_none(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=repr)


def _from_json(raw: str | None) -> Any:
    if raw is None:
        return None
    return json.loads(raw)


@dataclass
class SpanRecord:
    id: str
    run_id: str
    seq: int
    name: str
    kind: SpanKind
    effect: EffectKind = "read"
    status: SpanStatus = "ok"
    parent_id: str | None = None
    model: str | None = None
    input: Any = None
    output: Any = None
    context: Any = None
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    replayed_from_span_id: str | None = None
    overridden: bool = False
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "seq": self.seq,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "effect": self.effect,
            "status": self.status,
            "model": self.model,
            "input": deepcopy(self.input),
            "output": deepcopy(self.output),
            "context": deepcopy(self.context),
            "error": self.error,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": round(self.latency_ms, 3),
            "replayed_from_span_id": self.replayed_from_span_id,
            "overridden": self.overridden,
            "created_at": self.created_at,
        }


@dataclass
class RunRecord:
    id: str
    name: str
    status: str
    started_at: str
    mode: ExecutionMode = "recorded"
    finished_at: str | None = None
    parent_run_id: str | None = None
    forked_from_span_id: str | None = None
    overrides: dict[str, Any] = field(default_factory=dict)
    evidence_status: str | None = None
    evidence: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    decision: Any = None
    spans: list[SpanRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "mode": self.mode,
            "status": self.status,
            "parent_run_id": self.parent_run_id,
            "forked_from_span_id": self.forked_from_span_id,
            "overrides": deepcopy(self.overrides),
            "evidence_status": self.evidence_status,
            "evidence": deepcopy(self.evidence),
            "metadata": deepcopy(self.metadata),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "latency_ms": round(self.latency_ms, 3),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "decision": deepcopy(self.decision),
            "spans": [s.to_dict() for s in sorted(self.spans, key=lambda x: x.seq)],
        }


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


class RunnerRegistry:
    """Maps run names to executable Python agent functions for true Studio re-execution."""

    def __init__(self) -> None:
        self._runners: dict[str, Callable[[], Any]] = {}

    def register(self, run_name: str, agent_fn: Callable[[], Any]) -> None:
        self._runners[run_name] = agent_fn

    def get(self, run_name: str) -> Callable[[], Any] | None:
        return self._runners.get(run_name)

    def names(self) -> list[str]:
        return sorted(self._runners.keys())


RUNNERS = RunnerRegistry()


def register_runner(run_name: str, agent_fn: Callable[[], Any]) -> None:
    """Register an executable agent callable for true re-execution forks."""
    RUNNERS.register(run_name, agent_fn)


_DIRECT_OVERRIDE_KEYS = {"output", "context", "model", "kwargs", "input"}


@dataclass
class _ReplayPlan:
    source_run: RunRecord
    fork_seq: int
    overrides: dict[str, Any]
    allow_side_effects: bool = False
    _source_by_seq: dict[int, SpanRecord] = field(init=False)
    _fork_ancestors: set[str] = field(default_factory=set, init=False)
    _consumed_plain_names: set[str] = field(default_factory=set, init=False)

    def __post_init__(self) -> None:
        self._source_by_seq = {s.seq: s for s in self.source_run.spans}
        by_id = {s.id: s for s in self.source_run.spans}
        target = self._source_by_seq.get(self.fork_seq)
        parent_id = target.parent_id if target is not None else None
        while parent_id in by_id and parent_id not in self._fork_ancestors:
            self._fork_ancestors.add(parent_id)
            parent_id = by_id[parent_id].parent_id

    def cached_span(self, seq: int, name: str) -> SpanRecord | None:
        if seq >= self.fork_seq:
            return None
        prior = self._source_by_seq.get(seq)
        if prior is None or prior.name != name:
            return None
        # A step enclosing the fork point must run again, or the fork point is never reached.
        # Blocked and uncomputed steps have no recorded result to replay.
        if prior.id in self._fork_ancestors or prior.status in ("blocked", "uncomputed"):
            return None
        return prior

    def skipped_children(self, seq: int, name: str) -> list[SpanRecord]:
        """Recorded descendants that do not run when the step at ``seq`` is not executed."""
        prior = self._source_by_seq.get(seq)
        if prior is None or prior.name != name:
            return []
        inside = {prior.id}
        found: list[SpanRecord] = []
        for span in sorted(self.source_run.spans, key=lambda s: s.seq):
            if span.seq > seq and span.parent_id in inside:
                inside.add(span.id)
                found.append(span)
        return found

    def override_for(self, seq: int, name: str) -> dict[str, Any] | None:
        # Upstream steps strictly before fork_seq are never overridden.
        if seq < self.fork_seq:
            return None
        prior = self._source_by_seq.get(seq)
        if prior is not None and prior.name != name:
            prior = None  # Execution diverged: this is not the step that span ID refers to.
        # 1. Exact span ID key (unambiguous across repeated tool names)
        if prior is not None and prior.id in self.overrides and isinstance(self.overrides[prior.id], dict):
            return deepcopy(self.overrides[prior.id])
        # 2. Exact "name#seq" or integer/string seq key
        for exact_key in (f"{name}#{seq}", seq, str(seq)):
            if exact_key in self.overrides and isinstance(self.overrides[exact_key], dict):
                return deepcopy(self.overrides[exact_key])
        # 3. Direct flat override dict applies ONLY to the targeted fork_seq
        if seq == self.fork_seq:
            if name in self.overrides and isinstance(self.overrides[name], dict):
                self._consumed_plain_names.add(name)
                return deepcopy(self.overrides[name])
            if "*" in self.overrides and isinstance(self.overrides["*"], dict):
                return deepcopy(self.overrides["*"])
            if self.overrides and set(self.overrides.keys()).issubset(_DIRECT_OVERRIDE_KEYS):
                return deepcopy(self.overrides)
            return None
        # 4. Downstream span matched by plain name (applied at most once per name, never re-firing earlier spans)
        if name in self.overrides and name not in self._consumed_plain_names and isinstance(self.overrides[name], dict):
            self._consumed_plain_names.add(name)
            return deepcopy(self.overrides[name])
        return None


_ACTIVE_SESSION: ContextVar[TraceSession | None] = ContextVar("vitryc_active_session", default=None)
_DEFAULT_STORE: ContextVar[ExecutionStore | None] = ContextVar("vitryc_default_store", default=None)
# The step now running, with its session. Concurrent async steps each see their own.
_PARENT_STEP: ContextVar[tuple[TraceSession, str] | None] = ContextVar(
    "vitryc_parent_step", default=None
)


def start(
    store: ExecutionStore | str | Path | None = None,
    *,
    stream_url: str | None = None,
) -> ExecutionStore:
    """Configure the active local-first Vitryc execution store."""
    import os

    if store is None:
        store = os.getenv("VITRYC_TRACES_DB", ".vitryc/traces.sqlite3")
    instance = store if isinstance(store, ExecutionStore) else ExecutionStore(store)
    _DEFAULT_STORE.set(instance)
    if stream_url:
        instance._stream_url = stream_url  # type: ignore[attr-defined]
    return instance


def current_session() -> TraceSession | None:
    return _ACTIVE_SESSION.get()


@dataclass
class _LiveStep:
    """A step that passed the guard and is about to run."""

    span: SpanRecord
    args: tuple[Any, ...]
    kwargs: dict[str, Any]
    outer: tuple[TraceSession, str] | None
    t0: float


@dataclass
class _SkippedStep:
    """A step whose result came from the recording or an override."""

    value: Any


class TraceSession:
    """Records a full agent execution tree and supports deterministic cassette replay."""

    def __init__(
        self,
        name: str,
        *,
        store: ExecutionStore | None = None,
        metadata: dict[str, Any] | None = None,
        redact: Callable[[Any], Any] | None = None,
        replay_plan: _ReplayPlan | None = None,
        mode: ExecutionMode = "recorded",
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.store = store or _DEFAULT_STORE.get() or ExecutionStore(":memory:")
        self._redact = redact
        # Redactors of traces now open inside this fork, keyed by trace, outermost first.
        self._inner_redacts: dict[int, Callable[[Any], Any]] = {}
        self._hidden_block: str | None = None
        self.replay_plan = replay_plan
        self.on_event = on_event
        self._delegate: TraceSession | None = None
        self.run = RunRecord(
            id=uuid4().hex,
            name=name,
            mode=mode,
            status="running",
            started_at=_utc_now(),
            parent_run_id=replay_plan.source_run.id if replay_plan else None,
            forked_from_span_id=(
                replay_plan._source_by_seq[replay_plan.fork_seq].id
                if replay_plan and replay_plan.fork_seq in replay_plan._source_by_seq
                else None
            ),
            overrides=_safe_mapping(replay_plan.overrides) if replay_plan else {},
            metadata=_safe_mapping(dict(metadata or {})),
        )
        self._next_seq: int = 0
        self._t0 = time.perf_counter()
        self._token: Any = None

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.on_event is not None:
            self.on_event({"type": event_type, "run_id": self.run.id, "payload": payload})

    def redact(self, value: Any) -> Any:
        """Apply every redactor in force. Overlapping async traces redact more, never less."""
        for inner in reversed(list(self._inner_redacts.values())):
            value = inner(value)
        return self._redact(value) if self._redact is not None else value

    def __enter__(self) -> TraceSession:
        outer = _ACTIVE_SESSION.get()
        # CRITICAL: Never allow a nested `with trace(...)` inside an active `fork_run()`
        # to replace the replay-guarded session or drop write-tool restrictions!
        if outer is not None and outer.replay_plan is not None and self.replay_plan is None:
            self._delegate = outer
            self.run = outer.run
            self.store = outer.store
            if self._redact is not None:
                # The agent's own redaction must keep applying to what the fork records.
                outer._inner_redacts[id(self)] = self._redact
            return outer
        # Emit first: if the subscriber raises, no session is left active.
        self._emit(
            "run.started",
            {"name": self.run.name, "mode": self.run.mode, "parent_run_id": self.run.parent_run_id},
        )
        self._token = _ACTIVE_SESSION.set(self)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Literal[False]:
        if self._delegate is not None:
            self._delegate._inner_redacts.pop(id(self), None)
            self._delegate = None
            return False
        try:
            self._finalize(exc_type, exc)
        finally:
            # Always release the session. A failed save must not leave its replay
            # guard active for unrelated calls that follow.
            if self._token is not None:
                _ACTIVE_SESSION.reset(self._token)
                self._token = None
        # Last, so that nothing the subscriber does is recorded as part of this run.
        self._emit("run.finished", self.run.to_dict())
        return False

    def _finalize(self, exc_type: Any, exc: Any) -> None:
        self.run.spans.sort(key=lambda s: s.seq)
        self.run.finished_at = _utc_now()
        self.run.latency_ms = (time.perf_counter() - self._t0) * 1000.0
        self.run.input_tokens = sum(s.input_tokens for s in self.run.spans)
        self.run.output_tokens = sum(s.output_tokens for s in self.run.spans)
        if exc is not None:
            if isinstance(exc, SideEffectBlocked):
                self.run.status = "blocked"
                self.run.metadata["blocked"] = str(exc)
            else:
                self.run.status = "error"
                self.run.metadata["error"] = f"{exc_type.__name__}: {exc}"
                if self._hidden_block is not None:
                    self.run.metadata["blocked"] = self._hidden_block
        elif self._hidden_block is not None:
            self.run.status = "blocked"
            self.run.metadata["blocked"] = self._hidden_block
        elif any(s.status == "blocked" for s in self.run.spans):
            self.run.status = "blocked"
        elif any(s.error is not None and s.status in ("error", "replayed") for s in self.run.spans):
            self.run.status = "error"
        else:
            self.run.status = "ok"
        self.store.save_run(self.run)

    def _skip_children(self, seq: int, name: str) -> None:
        """Reserve the sequence numbers of nested steps that will not run in this fork."""
        assert self.replay_plan is not None
        for child in self.replay_plan.skipped_children(seq, name):
            self._next_seq = max(self._next_seq, child.seq + 1)

    def set_decision(self, decision: Any) -> None:
        if self._delegate is not None:
            self._delegate.set_decision(decision)
            return
        self.run.decision = self.redact(_safe_snapshot(decision))

    def attach_evidence(self, status: str, details: dict[str, Any]) -> None:
        if self._delegate is not None:
            self._delegate.attach_evidence(status, details)
            return
        self.run.evidence_status = status
        self.run.evidence = self.redact(_safe_snapshot(details))

    def step(
        self,
        name: str,
        fn: Callable[..., Any],
        *,
        fn_args: tuple[Any, ...] = (),
        fn_kwargs: dict[str, Any] | None = None,
        kind: SpanKind = "tool",
        effect: EffectKind = "unknown",
        model: str | None = None,
        context: Any = None,
        context_key: str | None = None,
        serialize_output: Callable[[Any], Any] | None = None,
        deserialize_output: Callable[[Any], Any] | None = None,
    ) -> Any:
        """Execute (or cassette-replay / override / guard) one recorded step."""
        if self._delegate is not None:
            return self._delegate.step(
                name,
                fn,
                fn_args=fn_args,
                fn_kwargs=fn_kwargs,
                kind=kind,
                effect=effect,
                model=model,
                context=context,
                context_key=context_key,
                serialize_output=serialize_output,
                deserialize_output=deserialize_output,
            )
        step = self._begin_step(
            name, fn_args, fn_kwargs, kind, effect, model, context, context_key, deserialize_output
        )
        if isinstance(step, _SkippedStep):
            return step.value
        try:
            raw_result = fn(*step.args, **step.kwargs)
        except Exception as exc:
            self._end_step(step, error=exc)
            raise
        finally:
            _PARENT_STEP.set(step.outer)
        self._end_step(step, raw_result, serialize_output)
        # Return exact native raw_result untouched so application code sees native SDK types!
        return raw_result

    async def _step_async(
        self,
        name: str,
        fn: Callable[..., Any],
        fn_args: tuple[Any, ...],
        fn_kwargs: dict[str, Any],
        kind: SpanKind,
        effect: EffectKind,
    ) -> Any:
        """``step`` for an ``async def`` tool: record what it returns, not the coroutine."""
        step = self._begin_step(name, fn_args, fn_kwargs, kind, effect)
        if isinstance(step, _SkippedStep):
            return step.value
        try:
            raw_result = await fn(*step.args, **step.kwargs)
        except Exception as exc:
            self._end_step(step, error=exc)
            raise
        finally:
            _PARENT_STEP.set(step.outer)
        self._end_step(step, raw_result)
        return raw_result

    def _begin_step(
        self,
        name: str,
        fn_args: tuple[Any, ...],
        fn_kwargs: dict[str, Any] | None,
        kind: SpanKind,
        effect: EffectKind,
        model: str | None = None,
        context: Any = None,
        context_key: str | None = None,
        deserialize_output: Callable[[Any], Any] | None = None,
    ) -> _LiveStep | _SkippedStep:
        """Replay, override or block a step, or clear it to run."""
        _check_effect(effect)
        # Allocate seq strictly at entry so nested child spans never collide with parents.
        seq = self._next_seq
        self._next_seq += 1
        outer = _PARENT_STEP.get()
        parent_id = outer[1] if outer is not None and outer[0] is self else None
        span_id = uuid4().hex

        args = tuple(fn_args)
        kwargs = dict(fn_kwargs or {})
        effective_context = context if context is not None else (
            kwargs.get(context_key) if context_key else kwargs.get("context")
        )
        effective_model = model if model is not None else kwargs.get("model")
        overridden = False

        if self.replay_plan is not None:
            cached = self.replay_plan.cached_span(seq, name)
            if cached is not None:
                replayed_output = deepcopy(cached.output)
                # The cached step's nested steps do not run again. Copy them so the fork stays
                # complete and every later step keeps its recorded sequence number.
                new_ids = {cached.id: span_id}
                for source in [cached, *self.replay_plan.skipped_children(seq, name)]:
                    new_id = new_ids.setdefault(source.id, uuid4().hex)
                    replayed = SpanRecord(
                        id=new_id,
                        run_id=self.run.id,
                        seq=source.seq,
                        parent_id=(
                            parent_id if source is cached else new_ids.get(source.parent_id or "")
                        ),
                        name=source.name,
                        kind=source.kind,
                        effect=source.effect,
                        status=(
                            source.status
                            if source.status in ("blocked", "uncomputed")
                            else "replayed"
                        ),
                        model=source.model,
                        input=deepcopy(source.input),
                        output=deepcopy(source.output),
                        context=deepcopy(source.context),
                        error=source.error,
                        input_tokens=source.input_tokens,
                        output_tokens=source.output_tokens,
                        latency_ms=0.0,
                        replayed_from_span_id=source.id,
                        overridden=False,
                    )
                    self.run.spans.append(replayed)
                    self._next_seq = max(self._next_seq, source.seq + 1)
                    self._emit("span.replayed", replayed.to_dict())
                if cached.error is not None:
                    raise _replayed_error(name, cached.error)
                return _SkippedStep(
                    deserialize_output(deepcopy(replayed_output))
                    if deserialize_output is not None
                    else deepcopy(replayed_output)
                )

            override = self.replay_plan.override_for(seq, name)
            if override:
                overridden = True
                if "output" in override:
                    self._skip_children(seq, name)
                    out_snapshot = _safe_snapshot(override["output"])
                    in_snapshot = _safe_snapshot({"args": list(args), "kwargs": dict(kwargs)})
                    ctx_snapshot = _safe_snapshot(override.get("context", effective_context))
                    span = SpanRecord(
                        id=span_id,
                        run_id=self.run.id,
                        seq=seq,
                        parent_id=parent_id,
                        name=name,
                        kind=kind,
                        effect=effect,
                        status="ok",
                        model=override.get("model", effective_model),
                        input=self.redact(in_snapshot),
                        output=self.redact(out_snapshot),
                        context=self.redact(ctx_snapshot),
                        overridden=True,
                    )
                    self.run.spans.append(span)
                    self._emit("span.overridden", span.to_dict())
                    return _SkippedStep(
                        deserialize_output(deepcopy(override["output"]))
                        if deserialize_output is not None
                        else deepcopy(override["output"])
                    )
                if "context" in override:
                    effective_context = deepcopy(override["context"])
                    if context_key is not None:
                        kwargs[context_key] = deepcopy(effective_context)
                    elif "context" in kwargs:
                        kwargs["context"] = deepcopy(effective_context)
                if "model" in override:
                    effective_model = override["model"]
                    if "model" in kwargs:
                        kwargs["model"] = effective_model
                if "kwargs" in override and isinstance(override["kwargs"], dict):
                    kwargs.update(deepcopy(override["kwargs"]))
                    if context_key is not None and context_key in override["kwargs"]:
                        effective_context = deepcopy(kwargs[context_key])

        # Two guards: this session's own, and the process-wide one, which also covers sessions
        # opened in worker threads or carried in from an earlier fork that allowed writes.
        own_guard = self.replay_plan is not None and self.replay_plan.allow_side_effects is not True
        if effect != "read" and (own_guard or fork_guard.writes_forbidden()):
            if self.replay_plan is not None:
                self._skip_children(seq, name)
            error = SideEffectBlocked(name, name, effect)
            blocked = SpanRecord(
                id=span_id,
                run_id=self.run.id,
                seq=seq,
                parent_id=parent_id,
                name=name,
                kind=kind,
                effect=effect,
                status="blocked",
                model=effective_model,
                input=self.redact(_safe_snapshot({"args": list(args), "kwargs": dict(kwargs)})),
                context=self.redact(_safe_snapshot(effective_context)),
                error=str(error),
                overridden=overridden,
            )
            self.run.spans.append(blocked)
            self._emit("span.blocked", blocked.to_dict())
            self._hidden_block = str(error)
            if not own_guard or self.run.status != "running":
                # Not a step of the running fork, so its own record would not show this.
                fork_guard.note_blocked(str(error))
            raise error

        # Snapshot inputs BEFORE executing fn so in-place mutations inside fn never alter recorded input.
        input_snapshot = _safe_snapshot({"args": list(args), "kwargs": dict(kwargs)})
        context_snapshot = _safe_snapshot(effective_context)

        span = SpanRecord(
            id=span_id,
            run_id=self.run.id,
            seq=seq,
            parent_id=parent_id,
            name=name,
            kind=kind,
            effect=effect,
            model=effective_model,
            input=self.redact(input_snapshot),
            context=self.redact(context_snapshot),
            overridden=overridden,
        )
        _PARENT_STEP.set((self, span_id))
        return _LiveStep(span, args, kwargs, outer, time.perf_counter())

    def _end_step(
        self,
        step: _LiveStep,
        raw_result: Any = None,
        serialize_output: Callable[[Any], Any] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        """Record how a live step finished."""
        span = step.span
        span.latency_ms = (time.perf_counter() - step.t0) * 1000.0
        if error is not None:
            span.status = "error"
            span.error = f"{type(error).__name__}: {error}"
        else:
            plain_output = _safe_snapshot(
                serialize_output(raw_result) if serialize_output is not None else raw_result
            )
            span.input_tokens, span.output_tokens = _extract_tokens(plain_output)
            span.output = self.redact(plain_output)
        self.run.spans.append(span)
        self._emit("span.error" if error is not None else "span.completed", span.to_dict())


def _check_effect(effect: Any) -> None:
    if effect not in EFFECTS:
        raise ValueError(f"effect must be 'read', 'write' or 'external', not {effect!r}")


def _extract_tokens(result: Any) -> tuple[int, int]:
    if not isinstance(result, dict):
        return 0, 0
    usage = result.get("usage")
    if not isinstance(usage, dict):
        return 0, 0
    in_tok = usage.get("input_tokens") or usage.get("prompt_tokens") or 0
    out_tok = usage.get("output_tokens") or usage.get("completion_tokens") or 0
    return (
        int(in_tok) if type(in_tok) is int and in_tok >= 0 else 0,
        int(out_tok) if type(out_tok) is int and out_tok >= 0 else 0,
    )


def trace(
    name: str,
    *,
    store: ExecutionStore | None = None,
    metadata: dict[str, Any] | None = None,
    redact: Callable[[Any], Any] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> TraceSession:
    """Open a full-payload agent execution trace (replay-safe if nested inside ``fork_run``)."""
    return TraceSession(name, store=store, metadata=metadata, redact=redact, on_event=on_event)


def tool(
    *,
    name: str | None = None,
    kind: SpanKind = "tool",
    effect: EffectKind | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Instrument any Python callable for DevTools inspection and Fork & Replay.

    Label every tool: ``read`` if it is safe to repeat, ``write`` or ``external`` if not.
    A tool with no label runs normally, but a guarded fork blocks it like a write.
    """
    label: EffectKind = "unknown" if effect is None else effect
    _check_effect(label)

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        span_name = name or fn.__name__

        if inspect.iscoroutinefunction(fn):

            @wraps(fn)
            async def wrapped_async(*args: Any, **kwargs: Any) -> Any:
                session = current_session()
                if session is None:
                    fork_guard.refuse_write(span_name, label)
                    return await fn(*args, **kwargs)
                return await session._step_async(span_name, fn, args, kwargs, kind, label)

            return wrapped_async

        @wraps(fn)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            session = current_session()
            if session is None:
                fork_guard.refuse_write(span_name, label)
                return fn(*args, **kwargs)
            return session.step(
                span_name,
                fn,
                fn_args=args,
                fn_kwargs=kwargs,
                kind=kind,
                effect=label,
            )

        return wrapped

    return decorator


def resolve_fork_seq(source: RunRecord, from_span: str | int) -> int:
    """Resolve a span selector (int seq, span id, 'name#seq', or name) to a concrete seq."""
    if type(from_span) is int:  # Not isinstance: True and False are ints too.
        fork_seq = from_span
    elif isinstance(from_span, str):
        # 1. Exact span ID match
        by_id = [s.seq for s in source.spans if s.id == from_span]
        if by_id:
            fork_seq = by_id[0]
        # 2. Exact "name#seq" match
        elif "#" in from_span:
            name_part, _, seq_part = from_span.rpartition("#")
            if seq_part.isdigit():
                target_seq = int(seq_part)
                matched = [s.seq for s in source.spans if s.seq == target_seq and s.name == name_part]
                if not matched:
                    raise KeyError(f"Unknown span '{from_span}' in run '{source.id}'")
                fork_seq = matched[0]
            else:
                raise KeyError(f"Unknown span '{from_span}' in run '{source.id}'")
        # 3. Numeric string seq
        elif from_span.isdigit():
            fork_seq = int(from_span)
        # 4. Name match
        else:
            matches = [s.seq for s in source.spans if s.name == from_span]
            if not matches:
                raise KeyError(f"Unknown span '{from_span}' in run '{source.id}'")
            fork_seq = matches[0]
    else:
        raise ValueError("from_span must be an int seq, span id, 'name#seq', or span name")

    # Forks can have gaps where nested steps were skipped, so check membership, not length.
    if all(s.seq != fork_seq for s in source.spans):
        raise ValueError(f"fork_seq {fork_seq} is not a recorded step of run '{source.id}'")
    return fork_seq


def fork_run(
    store: ExecutionStore,
    run_id: str,
    *,
    from_span: str | int,
    agent_fn: Callable[[], Any],
    overrides: dict[str, Any] | None = None,
    allow_side_effects: bool = False,
    redact: Callable[[Any], Any] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    unsafe_in_process: bool = False,
) -> RunRecord:
    """Branch a recorded run at ``from_span`` and truly re-execute downstream steps.

    The fork runs in a new Python process, where functions wrapped with ``@vitryc.tool`` are
    blocked unless labelled ``read``. Code that is not wrapped is not blocked: this is not a
    sandbox. ``agent_fn`` must be importable and starts from freshly imported modules,
    ``on_event`` receives the events here, unguarded, when the fork ends, and an exception
    is rebuilt from its type name and text, or arrives as ``ReplayedStepError``.

    ``unsafe_in_process=True`` runs the fork in this process, for closures and notebooks. It
    is not a safety boundary: work started before the fork or left running after it can
    still write, and unrelated tools not labelled ``read`` fail here until the fork ends.

    ``allow_side_effects=True`` turns the guard off and runs the fork in this process.
    """
    if type(allow_side_effects) is not bool:  # bool("false") is True and would run live writes.
        raise ValueError("allow_side_effects must be True or False")
    source = store.get_run(run_id)
    if source is None:
        raise KeyError(f"Unknown run_id: {run_id}")
    fork_seq = resolve_fork_seq(source, from_span)

    # A fork started inside a guarded fork cannot grant itself live side effects.
    outer = current_session()
    if fork_guard.writes_forbidden() or (
        outer is not None
        and outer.replay_plan is not None
        and outer.replay_plan.allow_side_effects is not True
    ):
        allow_side_effects = False
    # A fork nested inside a fork's own process is already in a guarded one.
    own_process = unsafe_in_process is not True and not fork_guard._PROCESS_GUARDED
    if own_process and not allow_side_effects:
        return fork_guard.run_in_own_process(
            store,
            source,
            fork_seq,
            agent_fn=agent_fn,
            overrides=dict(overrides or {}),
            redact=redact,
            on_event=on_event,
        )

    # Outcome notes describe the source run, not this one.
    inherited = {k: v for k, v in source.metadata.items() if k not in ("blocked", "error")}
    plan = _ReplayPlan(
        source_run=source,
        fork_seq=fork_seq,
        overrides=deepcopy(dict(overrides or {})),
        allow_side_effects=allow_side_effects,
    )
    session = TraceSession(
        source.name,
        store=store,
        mode="reexecution",
        metadata={**inherited, "forked": True, "mode": "reexecution"},
        redact=redact,
        replay_plan=plan,
        on_event=on_event,
    )
    guard = nullcontext() if allow_side_effects else fork_guard.guarded(session)
    agent_block = None
    with guard:
        try:
            with session:
                try:
                    result = agent_fn()
                    if session.run.decision is None and result is not None:
                        session.set_decision(result)
                except SideEffectBlocked as exc:
                    agent_block = exc
                    raise
        except SideEffectBlocked as exc:
            if exc is not agent_block:
                raise  # It came from the caller's on_event, not from the agent.
    return session.run


def compare_runs(original: RunRecord, experiment: RunRecord) -> dict[str, Any]:
    """Compare an original run and a forked experiment across steps, mode, cost, and evidence."""
    orig_by_seq = {s.seq: s for s in original.spans}
    exp_by_seq = {s.seq: s for s in experiment.spans}
    # A branch can skip nested calls. Preserve real positions, not phantom steps in gaps.
    step_diffs: list[dict[str, Any]] = []
    for seq in sorted(orig_by_seq.keys() | exp_by_seq.keys()):
        left = orig_by_seq.get(seq)
        right = exp_by_seq.get(seq)
        changed_fields: list[str] = []
        if left is None or right is None:
            changed_fields.append("presence")
        else:
            for attr in ("name", "status", "model", "input", "output", "context", "error"):
                if getattr(left, attr) != getattr(right, attr):
                    changed_fields.append(attr)
        step_diffs.append(
            {
                "seq": seq,
                "name": (right.name if right else left.name if left else ""),
                "original_status": left.status if left else None,
                "experiment_status": right.status if right else None,
                "replayed": bool(right and right.status == "replayed"),
                "overridden": bool(right and right.overridden),
                "changed_fields": changed_fields,
                "original_output": deepcopy(left.output) if left else None,
                "experiment_output": deepcopy(right.output) if right else None,
            }
        )

    return {
        "original_run_id": original.id,
        "experiment_run_id": experiment.id,
        "mode": experiment.mode,
        "forked_from_span_id": experiment.forked_from_span_id,
        "overrides": deepcopy(experiment.overrides),
        "summary": {
            "mode": {"original": original.mode, "experiment": experiment.mode},
            "decision": {"original": original.decision, "experiment": experiment.decision},
            "status": {"original": original.status, "experiment": experiment.status},
            "evidence": {
                "original": original.evidence_status,
                "experiment": experiment.evidence_status,
            },
            "input_tokens": {
                "original": original.input_tokens,
                "experiment": experiment.input_tokens,
                "delta": experiment.input_tokens - original.input_tokens,
            },
            "output_tokens": {
                "original": original.output_tokens,
                "experiment": experiment.output_tokens,
                "delta": experiment.output_tokens - original.output_tokens,
            },
            "latency_ms": {
                "original": round(original.latency_ms, 3),
                "experiment": round(experiment.latency_ms, 3),
                "delta": round(experiment.latency_ms - original.latency_ms, 3),
            },
        },
        "replayed_steps": sum(1 for d in step_diffs if d["replayed"]),
        "diverged_steps": sum(
            1 for d in step_diffs if not d["replayed"] and (d["changed_fields"] or d["overridden"])
        ),
        "steps": step_diffs,
        "fingerprint": _fingerprint({"original": original.id, "experiment": experiment.id}),
    }
