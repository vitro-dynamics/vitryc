"""Vitryc public API: DevTools for AI agents — inspect, replay, intervene, compare, verify."""

from vitryc.execution import (
    RUNNERS,
    ExecutionStore,
    ReplayedStepError,
    RunRecord,
    RunnerRegistry,
    SideEffectBlocked,
    SpanRecord,
    TraceSession,
    compare_runs,
    current_session,
    fork_run,
    register_runner,
    start,
    tool,
    trace,
)
from vitryc.fork_guard import ForkUnavailable
from vitryc.integrations.connectors import EvidenceAdapter, EventExport, GitHubRun
from vitryc.integrations.providers import (
    MODEL_CATALOG,
    DevToolsLangChainRecorder,
    instrument,
    instrument_anthropic,
    instrument_gemini,
    instrument_google,
    instrument_grok,
    instrument_open_weights,
    instrument_openai,
    instrument_xai,
)
from vitryc.journal import operations
from vitryc.journal.archive import VersionConflict
from vitryc.observation.claims import verify_field
from vitryc.observation.compare import compare_traces
from vitryc.observation.runtime import Observer, replay, verify_neural
from vitryc.rules.builder import Contract, Intervention, Policy, Rule, policies, policy, policy_for
from vitryc.rules.orders import evaluate_order
from vitryc.sdk.attribution import attribute_action, decompose_span_atoms, walsh_banzhaf_degree2
from vitryc.sdk.evidence_audit import (
    MirroredEvidencePair,
    audit,
    build_audit_report,
    invariance_audit,
    mirrored_evidence_audit,
    ranked_context_audit,
    tool_robustness_audit,
)
from vitryc.sdk.localization import causal_bisect
from vitryc.sdk.scorecard import score_answers
from vitryc.sinks import (
    DatadogLogSink,
    HttpLogSink,
    JsonlSink,
    LangfuseSink,
    MultiSink,
    OtlpLogSink,
    SentryLogSink,
    import_trace_to_store,
)
from vitryc.simple import RecordedSession, check, guard, record, replay
from vitryc.streams import DurableStreamClient
from vitryc.tuning import check_trials, diagnose_trials, training_examples, trial_pin
from vitryc.wrap import PolicyViolationError, configure, reset_config, wrap

from . import review
from .sdk import Vitryc

__all__ = [
    "Vitryc",
    "RUNNERS",
    "RunnerRegistry",
    "register_runner",
    "ExecutionStore",
    "RunRecord",
    "SpanRecord",
    "TraceSession",
    "ReplayedStepError",
    "ForkUnavailable",
    "SideEffectBlocked",
    "start",
    "trace",
    "tool",
    "wrap",
    "configure",
    "reset_config",
    "PolicyViolationError",
    "current_session",
    "fork_run",
    "compare_runs",
    "causal_bisect",
    "MirroredEvidencePair",
    "audit",
    "mirrored_evidence_audit",
    "ranked_context_audit",
    "invariance_audit",
    "tool_robustness_audit",
    "build_audit_report",
    "attribute_action",
    "decompose_span_atoms",
    "walsh_banzhaf_degree2",
    "guard",
    "record",
    "replay",
    "check",
    "RecordedSession",
    "DurableStreamClient",
    "JsonlSink",
    "HttpLogSink",
    "OtlpLogSink",
    "DatadogLogSink",
    "LangfuseSink",
    "SentryLogSink",
    "MultiSink",
    "import_trace_to_store",
    "MODEL_CATALOG",
    "instrument",
    "instrument_openai",
    "instrument_anthropic",
    "instrument_google",
    "instrument_gemini",
    "instrument_xai",
    "instrument_grok",
    "instrument_open_weights",
    "DevToolsLangChainRecorder",
    "VersionConflict",
    "EvidenceAdapter",
    "EventExport",
    "GitHubRun",
    "Observer",
    "replay",
    "verify_neural",
    "verify_field",
    "Rule",
    "Policy",
    "policy",
    "policy_for",
    "policies",
    "Contract",
    "Intervention",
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
