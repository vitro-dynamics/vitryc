"""Vitryc public API: DevTools for AI agents — inspect, replay, intervene, compare, verify."""

from vitryc.execution import (
    ExecutionStore,
    RunRecord,
    SideEffectBlocked,
    SpanRecord,
    TraceSession,
    compare_runs,
    current_session,
    fork_run,
    start,
    tool,
    trace,
)
from vitryc.integrations.connectors import EvidenceAdapter, EventExport, GitHubRun
from vitryc.journal import operations
from vitryc.journal.archive import VersionConflict
from vitryc.observation.claims import verify_field
from vitryc.observation.compare import compare_traces
from vitryc.observation.runtime import Observer, replay, verify_neural
from vitryc.rules.orders import evaluate_order
from vitryc.sdk.scorecard import score_answers
from vitryc.streams import DurableStreamClient
from vitryc.tuning import check_trials, diagnose_trials, training_examples, trial_pin

from . import review
from .sdk import Vitryc

__all__ = [
    "Vitryc",
    "ExecutionStore",
    "RunRecord",
    "SpanRecord",
    "TraceSession",
    "SideEffectBlocked",
    "start",
    "trace",
    "tool",
    "current_session",
    "fork_run",
    "compare_runs",
    "DurableStreamClient",
    "VersionConflict",
    "EvidenceAdapter",
    "EventExport",
    "GitHubRun",
    "Observer",
    "replay",
    "verify_neural",
    "verify_field",
    "evaluate_order",
    "score_answers",
    "diagnose_trials",
    "trial_pin",
    "check_trials",
    "training_examples",
    "compare_traces",
    "operations",
    "review",
]
