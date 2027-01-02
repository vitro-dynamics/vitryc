"""Plain-English 5-verb front door for Vitryc: ``guard``, ``record``, ``replay``, ``check``, ``compare``.

Hides factory boilerplate and research jargon behind five everyday verbs while
delegating 100% of the work to Vitryc's deterministic policy, write-lock,
provider instrumentation, and counterfactual audit engines.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator, Mapping

from vitryc.execution import ExecutionStore, RunRecord, TraceSession, compare_runs, fork_run, trace
from vitryc.integrations.providers import instrument as _instrument
from vitryc.sdk.evidence_audit import audit as _audit
from vitryc.wrap import wrap as _wrap

_DEFAULT_STORE: ExecutionStore | None = None


def _default_store() -> ExecutionStore:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = ExecutionStore(":memory:")
    return _DEFAULT_STORE


def _is_llm_client(target: Any) -> bool:
    """Detect native LLM provider clients (OpenAI, Claude, Gemini, xAI, DeepSeek, HF, Qwen)."""
    if isinstance(target, Mapping) or callable(target):
        return False
    messages = getattr(target, "messages", None)
    if messages is not None and hasattr(messages, "create"):
        return True
    models = getattr(target, "models", None)
    if (models is not None and hasattr(models, "generate_content")) or hasattr(target, "generate_content"):
        return True
    if hasattr(target, "chat_completion") or hasattr(target, "text_generation"):
        return True
    chat = getattr(target, "chat", None)
    completions = getattr(chat, "completions", None) if chat is not None else None
    responses = getattr(target, "responses", None)
    return bool(
        (completions is not None and hasattr(completions, "create"))
        or (responses is not None and hasattr(responses, "create"))
    )


def guard(
    target: Any,
    *,
    write: str | list[str] | tuple[str, ...] | None = None,
    read: str | list[str] | tuple[str, ...] | None = None,
    rules: Any = None,
    on_fail: str | Mapping[str, str] = "block",
    context: Mapping[str, Any] | Callable[[], Mapping[str, Any]] | None = None,
    on_deny: Callable[..., Any] | None = None,
    provider: Any = None,
    model: str | None = None,
    name_prefix: str | None = None,
    **kwargs: Any,
) -> Any:
    """Guard tool maps, agent functions, or LLM clients with one call.

    - Pass an LLM client (or ``provider=...``) to instrument model calls automatically:
        ``client = vitryc.guard(OpenAI())``
        ``client = vitryc.guard(client, provider="claude", model="claude-sonnet-4-6")``
    - Pass a dict of tools, function, or framework agent to enforce deterministic rules:
        ``tools = vitryc.guard({"fetch_order": fetch_order, "send_refund": send_refund},``
        ``    read=["fetch_*"], write=["send_*"], rules={"amount_cents": {"max": 50_000}})``
    """
    has_tool_opts = any(opt is not None for opt in (write, read, rules, context, on_deny))
    if provider is not None or (not has_tool_opts and _is_llm_client(target)):
        return _instrument(target, provider=provider, model=model, name_prefix=name_prefix)
    return _wrap(
        target,
        read=read,
        write=write,
        policy=rules,
        enforce=on_fail,
        context=context,
        on_deny=on_deny,
        **kwargs,
    )


class RecordedSession:
    """Friendly handle yielded by ``with vitryc.record("name") as run:``."""

    def __init__(self, session: TraceSession, store: ExecutionStore) -> None:
        self._session = session
        self.store = store

    @property
    def run(self) -> RunRecord:
        return self._session.run

    @property
    def id(self) -> str:
        return self._session.run.id

    @property
    def result(self) -> Any:
        return self._session.run.decision

    @result.setter
    def result(self, value: Any) -> None:
        self._session.set_decision(value)

    def set_decision(self, value: Any) -> None:
        self._session.set_decision(value)


@contextmanager
def record(
    name: str,
    *,
    store: ExecutionStore | None = None,
    on_event: Any = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[RecordedSession]:
    """Record every wrapped read, model call, and write attempt made by your agent.

    Uses an automatic local in-memory store when ``store`` is omitted, so you
    never have to construct ``ExecutionStore`` boilerplate just to get started.
    """
    active_store = store or _default_store()
    with trace(name, store=active_store, on_event=on_event, metadata=metadata) as session:
        yield RecordedSession(session, active_store)


def _resolve_run_and_store(
    run_or_session: RecordedSession | RunRecord | str,
    store: ExecutionStore | None,
) -> tuple[RunRecord | str, ExecutionStore]:
    if isinstance(run_or_session, RecordedSession):
        return run_or_session.run, store or run_or_session.store
    return run_or_session, store or _default_store()


def _normalize_changes(change: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Allow plain ``{"fetch_order": {"status": "canceled"}}`` or full ``{"fetch_order": {"output": ...}}``."""
    if not change:
        return {}
    overrides: dict[str, dict[str, Any]] = {}
    for step_key, val in change.items():
        if isinstance(val, dict) and val and set(val.keys()).issubset({"output", "input", "model", "kwargs"}):
            overrides[str(step_key)] = dict(val)
        else:
            overrides[str(step_key)] = {"output": val}
    return overrides


def replay(
    run: RecordedSession | RunRecord | str,
    agent: Callable[[], Any],
    *,
    from_step: str | int,
    change: Mapping[str, Any] | None = None,
    store: ExecutionStore | None = None,
    allow_writes: bool = False,
    unsafe_in_process: bool = True,
    on_event: Any = None,
) -> RunRecord:
    """Re-run an agent from ``from_step`` with a modified input/output/model at 0 live writes.

    Steps before ``from_step`` replay from the recording in 0 ms. Write tools stay
    locked by default (``allow_writes=False``).
    """
    resolved_run, active_store = _resolve_run_and_store(run, store)
    run_id = resolved_run.id if isinstance(resolved_run, RunRecord) else str(resolved_run)
    return fork_run(
        active_store,
        run_id,
        from_span=from_step,
        agent_fn=agent,
        overrides=_normalize_changes(change),
        allow_side_effects=allow_writes,
        unsafe_in_process=unsafe_in_process,
        on_event=on_event,
    )


def _summarize_check(report: dict[str, Any]) -> dict[str, Any]:
    """Build a plain-English summary on top of the full scientific audit report."""
    verdict = (report.get("policy_verdict") or {}).get("status", "not_checked")
    attr = report.get("attribution") or {}
    top_reasons = []
    for comp in (attr.get("components") or [])[:3]:
        step_name = comp.get("name") or comp.get("span_name")
        atoms = comp.get("atoms") or []
        if atoms:
            for atom in atoms[:3]:
                top_reasons.append(
                    {
                        "step": step_name,
                        "field": atom.get("label") or atom.get("key") or step_name,
                        "changed_decision": bool(atom.get("flipped_decision") or atom.get("decision_changed")),
                    }
                )
        else:
            top_reasons.append(
                {
                    "step": step_name,
                    "field": step_name,
                    "changed_decision": bool(comp.get("flipped_decision") or comp.get("decision_changed")),
                }
            )
    top_reasons = top_reasons[:3]

    hidden_pairs = [
        {
            "items": list(pair.get("pair") or []),
            "pattern": pair.get("relation") or "interaction",
        }
        for pair in (attr.get("pairwise_interactions") or [])
        if pair.get("relation") in ("redundant_pair", "joint_pair")
        or abs(float(pair.get("banzhaf_interaction", 0.0))) >= 0.25
    ]
    ranked = report.get("ranked_context")
    order_bias = None if ranked is None else not bool(ranked.get("ci_pass", True))
    tr = report.get("tool_robustness")
    handles_broken_tools = None if tr is None else bool(tr.get("ci_pass", True))
    inv = report.get("invariance")
    fairness_ok = None if inv is None else bool(inv.get("ci_pass", True))

    warnings: list[str] = []
    if verdict == "violation":
        warnings.append("A deterministic rule failed on the recorded facts.")
    elif verdict == "unknown":
        warnings.append("A required rule fact was missing (failed closed).")
    if order_bias is True:
        warnings.append("Reordering retrieved items flipped the decision (position bias).")
    if handles_broken_tools is False:
        warnings.append("Agent did not fail closed when an upstream tool returned broken or missing data.")
    if fairness_ok is False:
        warnings.append("Swapping a non-causal attribute (like locale or wording) changed the decision.")
    if hidden_pairs:
        warnings.append(f"Found {len(hidden_pairs)} interacting input pair(s) (backup or joint triggers).")

    return {
        "passed": bool(report.get("ci_pass", False)),
        "rule_verdict": verdict,
        "live_writes": 0,
        "top_reasons": top_reasons,
        "hidden_pairs": hidden_pairs,
        "order_bias": order_bias,
        "handles_broken_tools": handles_broken_tools,
        "fairness_ok": fairness_ok,
        "warnings": warnings,
    }


def check(
    run: RecordedSession | RunRecord | str,
    agent: Callable[[], Any] | None = None,
    *,
    rules: Any = None,
    check_pairs: bool = False,
    fault_test: bool = False,
    fairness: Mapping[str, Any] | None = None,
    store: ExecutionStore | None = None,
    unsafe_in_process: bool = True,
) -> dict[str, Any]:
    """Explain why an agent acted and test for hidden shortcuts, order bias, and broken tools.

    Plain-English options mapped to underlying research methods:
      - ``rules``: deterministic 3-valued fail-closed rules (Kleene K3)
      - ``check_pairs=True``: degree-2 Walsh/Banzhaf pairwise interactions (Grabisch et al., 2000)
      - ``fault_test=True``: stage-wise tool fault stress tests (ToolRobustBench, 2026)
      - ``fairness={...}``: out-of-policy attribute invariance swaps (StereACuLT, 2026)

    Always executes with Write Lock enabled (0 live writes).
    """
    resolved_run, active_store = _resolve_run_and_store(run, store)
    invariance_cfg: dict[str, Any] | None = None
    if fairness is not None:
        invariance_cfg = {
            "span_id": fairness.get("step") or fairness.get("span_id"),
            "field_key": fairness.get("field") or fairness.get("field_key"),
            "variants": fairness.get("variants") or fairness.get("attribute_variants"),
            "repeats": int(fairness.get("repeats", 2)),
        }
    report = _audit(
        resolved_run,
        store=active_store if agent is not None else None,
        agent=agent,
        policy=rules,
        interactions=check_pairs,
        tool_robustness=fault_test,
        invariance=invariance_cfg,
        unsafe_in_process=unsafe_in_process,
    )
    summary = _summarize_check(report)
    return {
        "passed": summary["passed"],
        "summary": summary,
        "details": report,
    }


def compare(
    original: RecordedSession | RunRecord,
    experiment: RecordedSession | RunRecord,
) -> dict[str, Any]:
    """Compare two recorded or replayed runs side by side across phases (Retrieve, Reason, Act, Verify)."""
    left = original.run if isinstance(original, RecordedSession) else original
    right = experiment.run if isinstance(experiment, RecordedSession) else experiment
    report = compare_runs(left, right)
    return {
        **report,
        "decision_changed": left.decision != right.decision,
    }
