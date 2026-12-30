"""1-line drop-in wrapper for Python agent frameworks, tool lists, dicts, and functions.

Zero external framework dependencies: duck-types plain functions, LangChain/LangGraph
BaseTool objects, OpenAI Agents SDK FunctionTool/Agent objects, CrewAI tools, and
Pydantic AI toolsets while preserving Vitryc's fail-closed write guard and optional
pre-write deterministic ``Policy`` enforcement.

Enforcement modes (``enforce=``):
    - ``"block"`` (default): stops live write (0 writes) and raises ``PolicyViolationError``.
    - ``"deny"``: stops live write (0 writes) and returns a structured refusal dict to the
      LLM so multi-step agent loops recover gracefully instead of crashing.
    - ``"alert"``: logs violation & fires sink alert while allowing shadow execution.

Examples::

    # Configure defaults once at app startup (optional)
    vitryc.configure(
        store=vitryc.ExecutionStore.from_env(),
        sinks=[vitryc.DatadogLogSink(api_key, only_alerts=True)],
        enforce="deny",
        context=lambda: {"environment": "production"},
    )

    # Wrap any tool list, dict, or agent in 1 line
    agent = vitryc.wrap(
        agent,
        read=["get_*", "fetch_*"],
        write=["send_wire", "refund_*"],
        policy={"amount_cents": {"max": 500_000}, "kyc_status": "verified"},
    )
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from copy import copy
import dataclasses
from fnmatch import fnmatchcase
import functools
import inspect
import json
from typing import Any, Literal

from vitryc.execution import (
    EFFECTS,
    EffectKind,
    ExecutionStore,
    SpanKind,
    current_session,
    tool,
    trace,
)
from vitryc.rules.builder import Policy
from vitryc.sinks import MultiSink

EnforceMode = Literal["block", "deny", "alert"]
_ENFORCE_MODES = frozenset({"block", "deny", "alert"})
ContextSource = Mapping[str, Any] | Callable[[], Mapping[str, Any]]
OnDenyHook = Callable[[str, dict[str, Any]], Any]

_DEFAULT_CONFIG: dict[str, Any] = {
    "store": None,
    "sinks": (),
    "enforce": "block",
    "context": None,
    "on_deny": None,
}


def configure(
    *,
    store: ExecutionStore | None = None,
    sink: Callable[[dict[str, Any]], Any] | None = None,
    sinks: Iterable[Callable[[dict[str, Any]], Any]] | None = None,
    enforce: EnforceMode | Mapping[str, EnforceMode] | None = None,
    context: ContextSource | None = None,
    on_deny: OnDenyHook | None = None,
) -> dict[str, Any]:
    """Configure app-wide Vitryc defaults once at startup (overridable per ``wrap()`` call)."""
    if store is not None:
        _DEFAULT_CONFIG["store"] = store
    if sink is not None or sinks is not None:
        combined: list[Callable[[dict[str, Any]], Any]] = []
        if sink is not None:
            combined.append(sink)
        if sinks is not None:
            combined.extend(sinks)
        _DEFAULT_CONFIG["sinks"] = tuple(combined)
    if enforce is not None:
        _validate_enforce(enforce)
        _DEFAULT_CONFIG["enforce"] = enforce
    if context is not None:
        _DEFAULT_CONFIG["context"] = context
    if on_deny is not None:
        _DEFAULT_CONFIG["on_deny"] = on_deny
    return dict(_DEFAULT_CONFIG)


def reset_config() -> None:
    """Reset module-level ``vitryc.configure()`` defaults (useful in tests)."""
    _DEFAULT_CONFIG["store"] = None
    _DEFAULT_CONFIG["sinks"] = ()
    _DEFAULT_CONFIG["enforce"] = "block"
    _DEFAULT_CONFIG["context"] = None
    _DEFAULT_CONFIG["on_deny"] = None


def _failed_rules(verdict: dict[str, Any]) -> list[str]:
    checks = verdict.get("checks")
    if isinstance(checks, list):
        names = [str(c.get("check")) for c in checks if isinstance(c, dict) and c.get("status") == "violation"]
        if names:
            return names
    raw_failed = verdict.get("failed")
    return [str(x) for x in raw_failed] if isinstance(raw_failed, list) else []


def _format_denial_reason(tool_name: str, status: str, failed: list[str], missing: list[str]) -> str:
    detail = (
        f"failed rules: {', '.join(failed)}"
        if failed
        else f"missing facts: {', '.join(missing)}"
        if missing
        else status
    )
    return f"Policy {status} before '{tool_name}': {detail}"


class PolicyViolationError(RuntimeError):
    """Raised before a live write tool executes when a Policy returns violation or unknown."""

    def __init__(self, tool_name: str, verdict: dict[str, Any]) -> None:
        self.tool_name = tool_name
        self.verdict = verdict
        self.status = str(verdict.get("status") or "violation")
        self.failed = _failed_rules(verdict)
        self.missing = [str(x) for x in (verdict.get("next") or [])]
        super().__init__(_format_denial_reason(tool_name, self.status, self.failed, self.missing))


def _patterns(values: str | Iterable[str] | None) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str):
        return (values,)
    return tuple(str(v) for v in values)


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatchcase(name, pat) or name == pat for pat in patterns)


def _validate_enforce(enforce: EnforceMode | Mapping[str, EnforceMode]) -> None:
    if isinstance(enforce, str):
        if enforce not in _ENFORCE_MODES:
            raise ValueError("enforce must be 'block', 'deny', or 'alert'")
        return
    if isinstance(enforce, Mapping):
        for pat, mode in enforce.items():
            if mode not in _ENFORCE_MODES:
                raise ValueError(f"enforce for {pat!r} must be 'block', 'deny', or 'alert'")
        return
    raise ValueError("enforce must be 'block', 'deny', 'alert', or a {tool_pattern: mode} mapping")


def resolve_effect(
    name: str,
    *,
    effect: EffectKind | None = None,
    effects: Mapping[str, EffectKind] | None = None,
    read: str | Iterable[str] | None = None,
    write: str | Iterable[str] | None = None,
    external: str | Iterable[str] | None = None,
    default_effect: EffectKind = "unknown",
) -> EffectKind:
    """Determine fail-closed tool effect from explicit param/kwarg overrides."""
    if effect is not None:
        if effect not in EFFECTS:
            raise ValueError(f"Unsupported effect {effect!r}; choose from {sorted(EFFECTS)}")
        return effect
    if effects and name in effects:
        chosen = effects[name]
        if chosen not in EFFECTS:
            raise ValueError(f"Unsupported effect {chosen!r} for {name!r}")
        return chosen
    # Safety precedence: write/external always win over read if patterns overlap.
    if _matches(name, _patterns(write)):
        return "write"
    if _matches(name, _patterns(external)):
        return "external"
    if _matches(name, _patterns(read)):
        return "read"
    if default_effect not in EFFECTS:
        raise ValueError(f"Unsupported default_effect {default_effect!r}")
    return default_effect


def _tool_name(obj: Any, fallback: str | None = None) -> str:
    if fallback:
        return fallback
    for attr in ("name", "__name__"):
        val = getattr(obj, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return type(obj).__name__


def _obj_to_mapping(val: Any) -> dict[str, Any] | None:
    """Extract a plain dict from dicts, dataclasses, Pydantic models, or JSON object strings."""
    if isinstance(val, Mapping):
        return dict(val)
    if dataclasses.is_dataclass(val) and not isinstance(val, type):
        return dataclasses.asdict(val)
    model_dump = getattr(val, "model_dump", None)
    if callable(model_dump):
        dumped = model_dump()
        if isinstance(dumped, Mapping):
            return dict(dumped)
    if isinstance(val, str):
        stripped = val.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                return None
            if isinstance(parsed, dict):
                return parsed
    return None


def _eval_context(source: ContextSource | None) -> dict[str, Any]:
    if source is None:
        return {}
    raw = source() if callable(source) else source
    if not isinstance(raw, Mapping):
        raise TypeError("context must be a mapping or callable returning a mapping")
    return dict(raw)


def _extract_default_facts(
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    context_sources: tuple[ContextSource, ...] = (),
) -> dict[str, Any]:
    """Merge facts in trust order: untrusted tool args < authoritative read spans < trusted context.

    Because authoritative ``read`` outputs and server-side ``context`` are applied AFTER
    LLM-supplied write arguments, a prompt-injected model cannot spoof facts already
    established by a read tool or server context (e.g. ``kyc_status`` or ``actor_role``).
    """
    merged: dict[str, Any] = {}
    # 1. Lowest trust: proposed write arguments from the caller / LLM
    for arg in args:
        parsed = _obj_to_mapping(arg)
        if parsed:
            merged.update(parsed)
    merged.update(kwargs)

    # 2. Authoritative upstream read spans in the active trace
    session = current_session()
    if session is not None:
        for span in session.run.spans:
            if span.effect == "read":
                parsed = _obj_to_mapping(span.output)
                if parsed:
                    merged.update(parsed)

    # 3. Highest trust: server-side trusted context (app-wide + per-wrap)
    for source in context_sources:
        merged.update(_eval_context(source))

    return merged


def _is_policy_like_mapping(value: Mapping[str, Any]) -> bool:
    """Return True if a mapping is a {tool_pattern: Policy} map rather than a single shorthand policy."""
    if not value:
        return False
    if "rules" in value and isinstance(value["rules"], list):
        return False
    return all(
        isinstance(v, Policy) or (isinstance(v, Mapping) and "rules" in v and isinstance(v["rules"], list))
        for v in value.values()
    )


def _coerce_policy(item: Any) -> Policy:
    if isinstance(item, Policy):
        return item
    if isinstance(item, Mapping):
        if "rules" in item and isinstance(item["rules"], list):
            return Policy.from_dict(dict(item))
        return Policy.from_spec(dict(item))
    raise TypeError(f"Expected a Policy or policy dict, got {type(item).__name__}")


def _resolve_policy(
    tool_name: str,
    policy: Policy | Mapping[str, Any] | None,
) -> Policy | None:
    if policy is None:
        return None
    if isinstance(policy, Policy):
        return policy
    if isinstance(policy, Mapping):
        if _is_policy_like_mapping(policy):
            if tool_name in policy:
                return _coerce_policy(policy[tool_name])
            for pattern, pol in policy.items():
                if fnmatchcase(tool_name, str(pattern)):
                    return _coerce_policy(pol)
            return None
        return _coerce_policy(policy)
    return None


def _resolve_enforce(
    tool_name: str,
    enforce: EnforceMode | Mapping[str, EnforceMode],
) -> EnforceMode:
    if isinstance(enforce, str):
        if enforce not in _ENFORCE_MODES:
            raise ValueError("enforce must be 'block', 'deny', or 'alert'")
        return enforce
    if isinstance(enforce, Mapping):
        chosen: EnforceMode | None = None
        if tool_name in enforce:
            chosen = enforce[tool_name]
        else:
            for pattern, mode in enforce.items():
                if fnmatchcase(tool_name, str(pattern)):
                    chosen = mode
                    break
        result: EnforceMode = chosen or "block"
        if result not in _ENFORCE_MODES:
            raise ValueError(f"enforce for {tool_name!r} must be 'block', 'deny', or 'alert'")
        return result
    raise ValueError("enforce must be 'block', 'deny', 'alert', or a {tool_pattern: mode} mapping")


def _compose_sinks(
    sink: Callable[[dict[str, Any]], Any] | None,
    sinks: Iterable[Callable[[dict[str, Any]], Any]] | None,
) -> Callable[[dict[str, Any]], Any] | None:
    items: list[Callable[[dict[str, Any]], Any]] = []
    if sink is not None:
        items.append(sink)
    if sinks is not None:
        items.extend(sinks)
    if not items:
        return None
    return items[0] if len(items) == 1 else MultiSink(*items)


def _apply_policy_gate(
    fn: Callable[..., Any],
    *,
    tool_name: str,
    policy: Policy,
    enforce: EnforceMode,
    facts: Callable[..., dict[str, Any]] | None,
    context_sources: tuple[ContextSource, ...],
    on_deny: OnDenyHook | None,
    on_event: Callable[[dict[str, Any]], Any] | None,
) -> Callable[..., Any]:
    """Evaluate a deterministic Policy right before a write/external/unknown tool executes."""
    if enforce not in _ENFORCE_MODES:
        raise ValueError("enforce must be 'block', 'deny', or 'alert'")

    def _check(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[bool, Any]:
        """Return (proceed, denial_payload_or_none)."""
        if facts is not None:
            extracted = facts(*args, **kwargs)
            if not isinstance(extracted, dict):
                raise TypeError("facts extractor must return a dict")
            # Server-side trusted context still overlays custom extractors if explicitly provided.
            for source in context_sources:
                extracted = {**extracted, **_eval_context(source)}
        else:
            extracted = _extract_default_facts(args, kwargs, context_sources=context_sources)

        # Scope facts strictly to fields referenced by the policy (strips unreferenced fields/PII).
        referenced = {r.left for r in policy.rules} | {r.right for r in policy.rules}
        scoped = {k: v for k, v in extracted.items() if k in referenced}
        verdict = policy.evaluate(scoped)
        status = str(verdict.get("status") or "unknown")
        failed = _failed_rules(verdict)
        missing = [str(x) for x in (verdict.get("next") or [])]
        session = current_session()
        evidence = {
            **verdict,
            "failed": failed,
            "tool": tool_name,
            "enforce": enforce,
            "facts": scoped,
        }
        if session is not None:
            session.attach_evidence(status, evidence)
        if on_event is not None:
            on_event(
                {
                    "type": f"policy.{status}",
                    "run_id": session.run.id if session is not None else None,
                    "name": tool_name,
                    "status": "blocked" if status != "clear" and enforce in ("block", "deny") else status,
                    "evidence_status": status,
                    "enforce": enforce,
                    "failed": failed,
                    "missing": missing,
                }
            )
        if status != "clear" and enforce in ("block", "deny"):
            denial: dict[str, Any] = {
                "blocked": True,
                "status": status,
                "tool": tool_name,
                "failed": failed,
                "missing": missing,
                "reason": _format_denial_reason(tool_name, status, failed, missing),
            }
            hook_result = on_deny(tool_name, denial) if on_deny is not None else None
            if enforce == "deny":
                return False, (hook_result if hook_result is not None else denial)
            raise PolicyViolationError(tool_name, verdict)
        return True, None

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def _async_gated(*args: Any, **kwargs: Any) -> Any:
            proceed, denial_payload = _check(args, kwargs)
            if not proceed:
                return denial_payload
            return await fn(*args, **kwargs)

        return _async_gated

    @functools.wraps(fn)
    def _sync_gated(*args: Any, **kwargs: Any) -> Any:
        proceed, denial_payload = _check(args, kwargs)
        if not proceed:
            return denial_payload
        return fn(*args, **kwargs)

    return _sync_gated


def _wrap_callable(
    fn: Callable[..., Any],
    *,
    resolved_name: str,
    resolved_kind: SpanKind,
    resolved_effect: EffectKind,
    active_policy: Policy | None,
    enforce: EnforceMode,
    facts: Callable[..., dict[str, Any]] | None,
    context_sources: tuple[ContextSource, ...],
    on_deny: OnDenyHook | None,
    on_event: Callable[[dict[str, Any]], Any] | None,
) -> Callable[..., Any]:
    target = fn
    if active_policy is not None and resolved_effect != "read":
        target = _apply_policy_gate(
            target,
            tool_name=resolved_name,
            policy=active_policy,
            enforce=enforce,
            facts=facts,
            context_sources=context_sources,
            on_deny=on_deny,
            on_event=on_event,
        )
    return tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(target)


def _wrap_tool_object(
    obj: Any,
    *,
    name: str | None = None,
    kind: SpanKind = "tool",
    effect: EffectKind | None = None,
    effects: Mapping[str, EffectKind] | None = None,
    read: str | Iterable[str] | None = None,
    write: str | Iterable[str] | None = None,
    external: str | Iterable[str] | None = None,
    default_effect: EffectKind = "unknown",
    policy: Policy | Mapping[str, Any] | None = None,
    enforce: EnforceMode | Mapping[str, EnforceMode] = "block",
    facts: Callable[..., dict[str, Any]] | None = None,
    context_sources: tuple[ContextSource, ...] = (),
    on_deny: OnDenyHook | None = None,
    on_event: Callable[[dict[str, Any]], Any] | None = None,
) -> Any:
    """Wrap one callable or framework tool object (LangChain, OpenAI Agents, CrewAI, Pydantic AI)."""
    resolved_name = _tool_name(obj, name)
    resolved_effect = resolve_effect(
        resolved_name,
        effect=effect,
        effects=effects,
        read=read,
        write=write,
        external=external,
        default_effect=default_effect,
    )
    resolved_kind: SpanKind = "retrieval" if kind == "tool" and resolved_effect == "read" else kind
    active_policy = _resolve_policy(resolved_name, policy)
    resolved_enforce = _resolve_enforce(resolved_name, enforce)
    wrap_kw = dict(
        resolved_name=resolved_name,
        resolved_kind=resolved_kind,
        resolved_effect=resolved_effect,
        active_policy=active_policy,
        enforce=resolved_enforce,
        facts=facts,
        context_sources=context_sources,
        on_deny=on_deny,
        on_event=on_event,
    )

    # 1. Plain Python function / async function / bound method
    if inspect.isfunction(obj) or inspect.ismethod(obj):
        return _wrap_callable(obj, **wrap_kw)

    # 2. Framework tool object (LangChain/LangGraph BaseTool, OpenAI Agents FunctionTool, CrewAI)
    cloned = copy(obj)
    wrapped_any = False

    if callable(getattr(cloned, "on_invoke_tool", None)):
        setattr(cloned, "on_invoke_tool", _wrap_callable(getattr(cloned, "on_invoke_tool"), **wrap_kw))
        wrapped_any = True

    if callable(getattr(cloned, "func", None)):
        setattr(cloned, "func", _wrap_callable(getattr(cloned, "func"), **wrap_kw))
        wrapped_any = True
    if callable(getattr(cloned, "coroutine", None)):
        setattr(cloned, "coroutine", _wrap_callable(getattr(cloned, "coroutine"), **wrap_kw))
        wrapped_any = True

    if not wrapped_any and callable(getattr(cloned, "_run", None)):
        setattr(cloned, "_run", _wrap_callable(getattr(cloned, "_run"), **wrap_kw))
        if callable(getattr(cloned, "_arun", None)):
            setattr(cloned, "_arun", _wrap_callable(getattr(cloned, "_arun"), **wrap_kw))
        wrapped_any = True

    if not wrapped_any:
        if callable(getattr(cloned, "invoke", None)):
            setattr(cloned, "invoke", _wrap_callable(getattr(cloned, "invoke"), **wrap_kw))
            wrapped_any = True
        elif callable(obj):
            return _wrap_callable(obj, **wrap_kw)

    return cloned if wrapped_any else obj


def _wrap_entrypoint(
    fn: Callable[..., Any],
    *,
    run_name: str,
    store: ExecutionStore | None,
    on_event: Callable[[dict[str, Any]], Any] | None,
    metadata: dict[str, Any] | None,
) -> Callable[..., Any]:
    if inspect.iscoroutinefunction(fn):

        async def _async_runner(*args: Any, **kwargs: Any) -> Any:
            if current_session() is not None:
                return await fn(*args, **kwargs)
            with trace(run_name, store=store, metadata=metadata, on_event=on_event) as sess:
                result = await fn(*args, **kwargs)
                if sess.run.decision is None and result is not None:
                    sess.set_decision(result)
                return result

        return _async_runner

    def _sync_runner(*args: Any, **kwargs: Any) -> Any:
        if current_session() is not None:
            return fn(*args, **kwargs)
        with trace(run_name, store=store, metadata=metadata, on_event=on_event) as sess:
            result = fn(*args, **kwargs)
            if sess.run.decision is None and result is not None:
                sess.set_decision(result)
            return result

    return _sync_runner


def wrap(
    target: Any,
    *,
    name: str | None = None,
    kind: SpanKind = "tool",
    effect: EffectKind | None = None,
    effects: Mapping[str, EffectKind] | None = None,
    read: str | Iterable[str] | None = None,
    write: str | Iterable[str] | None = None,
    external: str | Iterable[str] | None = None,
    default_effect: EffectKind = "unknown",
    policy: Policy | Mapping[str, Any] | None = None,
    enforce: EnforceMode | Mapping[str, EnforceMode] | None = None,
    facts: Callable[..., dict[str, Any]] | None = None,
    context: ContextSource | None = None,
    on_deny: OnDenyHook | None = None,
    store: ExecutionStore | None = None,
    sink: Callable[[dict[str, Any]], Any] | None = None,
    sinks: Iterable[Callable[[dict[str, Any]], Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Any:
    """Wrap a function, tool list/dict, or framework agent in 1 line with kwarg overrides.

    Inherits defaults set via ``vitryc.configure(...)`` when ``store``, ``sinks``,
    ``enforce``, ``context``, or ``on_deny`` are omitted.
    """
    eff_enforce = _DEFAULT_CONFIG["enforce"] if enforce is None else enforce
    _validate_enforce(eff_enforce)
    eff_store = _DEFAULT_CONFIG["store"] if store is None else store
    eff_on_deny = _DEFAULT_CONFIG["on_deny"] if on_deny is None else on_deny

    default_sinks = _DEFAULT_CONFIG["sinks"]
    eff_sinks: list[Callable[[dict[str, Any]], Any]] = []
    if sink is None and sinks is None:
        eff_sinks.extend(default_sinks)
    else:
        if sink is not None:
            eff_sinks.append(sink)
        if sinks is not None:
            eff_sinks.extend(sinks)
    on_event = _compose_sinks(None, eff_sinks)

    ctx_list: list[ContextSource] = []
    if _DEFAULT_CONFIG["context"] is not None:
        ctx_list.append(_DEFAULT_CONFIG["context"])
    if context is not None:
        ctx_list.append(context)
    context_sources = tuple(ctx_list)

    kw = dict(
        kind=kind,
        effect=effect,
        effects=effects,
        read=read,
        write=write,
        external=external,
        default_effect=default_effect,
        policy=policy,
        enforce=eff_enforce,
        facts=facts,
        context_sources=context_sources,
        on_deny=eff_on_deny,
        on_event=on_event,
    )

    if isinstance(target, Mapping):
        return {k: _wrap_tool_object(v, name=str(k), **kw) for k, v in target.items()}

    if isinstance(target, (list, tuple)):
        wrapped_items = [_wrap_tool_object(item, **kw) for item in target]
        return tuple(wrapped_items) if isinstance(target, tuple) else wrapped_items

    if hasattr(target, "tools") and isinstance(getattr(target, "tools"), (list, tuple, Mapping)):
        agent_copy = copy(target)
        agent_tools = getattr(agent_copy, "tools")
        setattr(
            agent_copy,
            "tools",
            wrap(
                agent_tools,
                policy=policy,
                enforce=eff_enforce,
                facts=facts,
                context=context,
                on_deny=eff_on_deny,
                sink=on_event,
                **{
                    k: v
                    for k, v in kw.items()
                    if k not in ("policy", "enforce", "facts", "context_sources", "on_deny", "on_event")
                },
            ),
        )
        run_name = name or _tool_name(agent_copy)
        if eff_store is not None or on_event is not None:
            for entry_attr in ("run", "invoke", "kickoff"):
                entry = getattr(agent_copy, entry_attr, None)
                if callable(entry):
                    setattr(
                        agent_copy,
                        entry_attr,
                        _wrap_entrypoint(
                            entry,
                            run_name=run_name,
                            store=eff_store,
                            on_event=on_event,
                            metadata=metadata,
                        ),
                    )
        return agent_copy

    return _wrap_tool_object(target, name=name, **kw)
