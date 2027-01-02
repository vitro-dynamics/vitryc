"""Vitryc: guard, record, replay, check, and compare AI agents with 0 live writes.

Core top-level API (5 plain-English verbs):
  - ``guard``   — guard tools, agents, or LLM clients (auto-detects providers)
  - ``record``  — record reads, model calls, and write attempts
  - ``replay``  — fork from any step with a changed read/model at 0 live writes
  - ``check``   — verify rules + explain why it acted + catch hidden pairs & broken tools
  - ``compare`` — diff two runs side by side across phases

Clean submodules for extensibility:
  - ``vitryc.rules``      — typed Policy builder, Rule helpers, .extend()
  - ``vitryc.providers``  — provider-typed instrument() & MODEL_CATALOG
  - ``vitryc.research``   — Walsh/Banzhaf, ToolRobustBench, attribution, causal bisect
  - ``vitryc.sinks``      — Sentry, OTLP, Datadog, Langfuse, JSONL, HTTP log sinks
  - ``vitryc.storage``    — ExecutionStore, RunRecord, SpanRecord, configure()
  - ``vitryc.errors``     — PolicyViolationError, SideEffectBlocked, ForkUnavailable
  - ``vitryc.bitemporal`` — two-clock bitemporal ledgers, Observer logs, and contracts
"""

from importlib import import_module
from typing import Any

from vitryc.rules.builder import policy as policy  # noqa: PLC0414 (prevent submodule shadowing)
from vitryc.simple import check, compare, guard, record, replay
from vitryc.wrap import wrap as wrap  # noqa: PLC0414 (prevent submodule shadowing)

__all__ = [
    "guard",
    "record",
    "replay",
    "check",
    "compare",
]

# Quiet backward-compatibility map so existing callers importing lower-level
# symbols directly from `vitryc` keep working without cluttering the 5-verb core.
_COMPAT_EXPORTS: dict[str, tuple[str, str]] = {
    "RecordedSession": ("vitryc.simple", "RecordedSession"),
    "instrument": ("vitryc.integrations.providers", "instrument"),
    "configure": ("vitryc.wrap", "configure"),
    "policy": ("vitryc.rules.builder", "policy"),
    "PolicyViolationError": ("vitryc.wrap", "PolicyViolationError"),
    "SideEffectBlocked": ("vitryc.execution", "SideEffectBlocked"),
    "ExecutionStore": ("vitryc.execution", "ExecutionStore"),
    "RUNNERS": ("vitryc.execution", "RUNNERS"),
    "RunnerRegistry": ("vitryc.execution", "RunnerRegistry"),
    "register_runner": ("vitryc.execution", "register_runner"),
    "RunRecord": ("vitryc.execution", "RunRecord"),
    "SpanRecord": ("vitryc.execution", "SpanRecord"),
    "TraceSession": ("vitryc.execution", "TraceSession"),
    "ReplayedStepError": ("vitryc.execution", "ReplayedStepError"),
    "ForkUnavailable": ("vitryc.fork_guard", "ForkUnavailable"),
    "start": ("vitryc.execution", "start"),
    "trace": ("vitryc.execution", "trace"),
    "tool": ("vitryc.execution", "tool"),
    "current_session": ("vitryc.execution", "current_session"),
    "fork_run": ("vitryc.execution", "fork_run"),
    "compare_runs": ("vitryc.execution", "compare_runs"),
    "wrap": ("vitryc.wrap", "wrap"),
    "reset_config": ("vitryc.wrap", "reset_config"),
    "Rule": ("vitryc.rules.builder", "Rule"),
    "Policy": ("vitryc.rules.builder", "Policy"),
    "policy_for": ("vitryc.rules.builder", "policy_for"),
    "policies": ("vitryc.rules.builder", "policies"),
    "Contract": ("vitryc.rules.builder", "Contract"),
    "Intervention": ("vitryc.rules.builder", "Intervention"),
    "evaluate_order": ("vitryc.rules.orders", "evaluate_order"),
    "audit": ("vitryc.sdk.evidence_audit", "audit"),
    "MirroredEvidencePair": ("vitryc.sdk.evidence_audit", "MirroredEvidencePair"),
    "mirrored_evidence_audit": ("vitryc.sdk.evidence_audit", "mirrored_evidence_audit"),
    "ranked_context_audit": ("vitryc.sdk.evidence_audit", "ranked_context_audit"),
    "invariance_audit": ("vitryc.sdk.evidence_audit", "invariance_audit"),
    "tool_robustness_audit": ("vitryc.sdk.evidence_audit", "tool_robustness_audit"),
    "build_audit_report": ("vitryc.sdk.evidence_audit", "build_audit_report"),
    "attribute_action": ("vitryc.sdk.attribution", "attribute_action"),
    "decompose_span_atoms": ("vitryc.sdk.attribution", "decompose_span_atoms"),
    "walsh_banzhaf_degree2": ("vitryc.sdk.attribution", "walsh_banzhaf_degree2"),
    "causal_bisect": ("vitryc.sdk.localization", "causal_bisect"),
    "DurableStreamClient": ("vitryc.streams", "DurableStreamClient"),
    "JsonlSink": ("vitryc.sinks", "JsonlSink"),
    "HttpLogSink": ("vitryc.sinks", "HttpLogSink"),
    "OtlpLogSink": ("vitryc.sinks", "OtlpLogSink"),
    "DatadogLogSink": ("vitryc.sinks", "DatadogLogSink"),
    "LangfuseSink": ("vitryc.sinks", "LangfuseSink"),
    "SentryLogSink": ("vitryc.sinks", "SentryLogSink"),
    "MultiSink": ("vitryc.sinks", "MultiSink"),
    "import_trace_to_store": ("vitryc.sinks", "import_trace_to_store"),
    "MODEL_CATALOG": ("vitryc.integrations.providers", "MODEL_CATALOG"),
    "instrument_openai": ("vitryc.integrations.providers", "instrument_openai"),
    "instrument_anthropic": ("vitryc.integrations.providers", "instrument_anthropic"),
    "instrument_google": ("vitryc.integrations.providers", "instrument_google"),
    "instrument_gemini": ("vitryc.integrations.providers", "instrument_gemini"),
    "instrument_xai": ("vitryc.integrations.providers", "instrument_xai"),
    "instrument_grok": ("vitryc.integrations.providers", "instrument_grok"),
    "instrument_open_weights": ("vitryc.integrations.providers", "instrument_open_weights"),
    "DevToolsLangChainRecorder": ("vitryc.integrations.providers", "DevToolsLangChainRecorder"),
    "VersionConflict": ("vitryc.journal.archive", "VersionConflict"),
    "EvidenceAdapter": ("vitryc.integrations.connectors", "EvidenceAdapter"),
    "EventExport": ("vitryc.integrations.connectors", "EventExport"),
    "GitHubRun": ("vitryc.integrations.connectors", "GitHubRun"),
    "Observer": ("vitryc.observation.runtime", "Observer"),
    "verify_neural": ("vitryc.observation.runtime", "verify_neural"),
    "verify_field": ("vitryc.observation.claims", "verify_field"),
    "compare_traces": ("vitryc.observation.compare", "compare_traces"),
    "score_answers": ("vitryc.sdk.scorecard", "score_answers"),
    "diagnose_trials": ("vitryc.tuning", "diagnose_trials"),
    "trial_pin": ("vitryc.tuning", "trial_pin"),
    "check_trials": ("vitryc.tuning", "check_trials"),
    "training_examples": ("vitryc.tuning", "training_examples"),
    "Vitryc": ("vitryc.sdk", "Vitryc"),
    "operations": ("vitryc.journal.operations", ""),
    "review": ("vitryc.review", ""),
    "rules": ("vitryc.rules", ""),
    "providers": ("vitryc.providers", ""),
    "research": ("vitryc.research", ""),
    "sinks": ("vitryc.sinks", ""),
    "storage": ("vitryc.storage", ""),
    "errors": ("vitryc.errors", ""),
    "bitemporal": ("vitryc.bitemporal", ""),
}


def __getattr__(name: str) -> Any:
    target = _COMPAT_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module 'vitryc' has no attribute {name!r}")
    mod_name, attr_name = target
    mod = import_module(mod_name)
    value = mod if not attr_name else getattr(mod, attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
