"""Core execution data models, canonical snapshot helpers, and runner registry.

Split from ``vitryc.execution`` for single-responsibility clarity; all public symbols
remain re-exported from ``vitryc.execution`` and ``vitryc``.
"""

from __future__ import annotations

import builtins
from copy import deepcopy
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Callable, Literal

from vitryc import fork_guard
from vitryc.fork_guard import SideEffectBlocked

SpanKind = Literal["agent", "model", "tool", "retrieval", "evidence", "custom"]
# "unknown" is a step nobody labelled. A guarded fork blocks it like a write.
EffectKind = Literal["read", "write", "external", "unknown"]
EFFECTS = ("read", "write", "external", "unknown")
SpanStatus = Literal["ok", "error", "blocked", "replayed", "uncomputed"]
ExecutionMode = Literal["recorded", "playback", "simulation", "reexecution"]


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


def _json_default(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return model_dump()
    return repr(value)


def _safe_snapshot(value: Any) -> Any:
    """Create a deep, immutable-from-caller snapshot safe for JSON storage."""
    try:
        copied = deepcopy(value)
    except Exception:
        copied = value
    try:
        return json.loads(json.dumps(copied, ensure_ascii=False, default=_json_default))
    except Exception:
        return repr(copied)


def _safe_mapping(value: dict[Any, Any]) -> dict[str, Any]:
    """JSON-safe copy with string keys, so saving a run can never fail on key types."""
    return {str(k): _safe_snapshot(v) for k, v in value.items()}


def _json_or_none(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=_json_default)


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
