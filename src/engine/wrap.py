"""1-line drop-in wrapper for Python agent frameworks, tool lists, dicts, and functions.

Zero external framework dependencies: duck-types plain functions, LangChain/LangGraph
BaseTool objects, OpenAI Agents SDK FunctionTool/Agent objects, CrewAI tools, and
Pydantic AI toolsets while preserving Vitryc's fail-closed write guard and optional
pre-write deterministic ``Policy`` enforcement.

Examples::

    # 1. Single function override
    fetch_order = vitryc.wrap(fetch_order, effect="read")
    issue_refund = vitryc.wrap(issue_refund, effect="write", policy=refund_policy)

    # 2. Wrap an entire tool list or dict in 1 line with glob/name overrides + policy
    tools = vitryc.wrap(
        [get_order, read_policy, issue_refund, send_email],
        read=["get_*", "read_*"],
        write=["issue_*"],
        external=["send_*"],
        policy=refund_policy,
        enforce="block",
    )

    # 3. Wrap a framework Agent (OpenAI Agents / CrewAI / LangGraph / custom) + policy + log sinks
    agent = vitryc.wrap(
        agent,
        read=["lookup_*", "fetch_*"],
        write=["refund_*", "deploy_*"],
        policy=wire_policy,
        enforce="block",   # or "alert" for shadow rollout into Datadog/OTel/Langfuse
        store=store,
        sinks=[datadog_sink, otlp_sink],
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

EnforceMode = Literal["block", "alert"]


def _failed_rules(verdict: dict[str, Any]) -> list[str]:
    checks = verdict.get("checks")
    if isinstance(checks, list):
        names = [str(c.get("check")) for c in checks if isinstance(c, dict) and c.get("status") == "violation"]
        if names:
            return names
    raw_failed = verdict.get("failed")
    return [str(x) for x in raw_failed] if isinstance(raw_failed, list) else []


class PolicyViolationError(RuntimeError):
    """Raised before a live write tool executes when a Policy returns violation or unknown."""

    def __init__(self, tool_name: str, verdict: dict[str, Any]) -> None:
        self.tool_name = tool_name
        self.verdict = verdict
        self.status = str(verdict.get("status") or "violation")
        failed = _failed_rules(verdict)
        missing = verdict.get("next") or []
        detail = (
            f"failed rules: {', '.join(failed)}"
            if failed
            else f"missing facts: {', '.join(missing)}"
            if missing
            else self.status
        )
        super().__init__(f"Policy {self.status} before '{tool_name}': {detail}")


def _patterns(values: str | Iterable[str] | None) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str):
        return (values,)
    return tuple(str(v) for v in values)


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatchcase(name, pat) or name == pat for pat in patterns)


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


def _extract_default_facts(args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
    """Merge upstream read-span facts with current tool call dict/dataclass/Pydantic/JSON/kwarg args."""
    merged: dict[str, Any] = {}
    session = current_session()
    if session is not None:
        for span in session.run.spans:
            if span.effect == "read":
                parsed = _obj_to_mapping(span.output)
                if parsed:
                    merged.update(parsed)
    for arg in args:
        parsed = _obj_to_mapping(arg)
        if parsed:
            merged.update(parsed)
    merged.update(kwargs)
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
        if enforce not in ("block", "alert"):
            raise ValueError("enforce must be 'block' or 'alert'")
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
        if result not in ("block", "alert"):
            raise ValueError(f"enforce for {tool_name!r} must be 'block' or 'alert'")
        return result
    raise ValueError("enforce must be 'block', 'alert', or a {tool_pattern: mode} mapping")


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
    on_event: Callable[[dict[str, Any]], Any] | None,
) -> Callable[..., Any]:
    """Evaluate a deterministic Policy right before a write/external/unknown tool executes."""
    if enforce not in ("block", "alert"):
        raise ValueError("enforce must be 'block' or 'alert'")

    def _check(args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        extracted = facts(*args, **kwargs) if facts is not None else _extract_default_facts(args, kwargs)
        if not isinstance(extracted, dict):
            raise TypeError("facts extractor must return a dict")
        # Scope facts strictly to fields referenced by the policy (strips unreferenced fields/PII).
        referenced = {r.left for r in policy.rules} | {r.right for r in policy.rules}
        scoped = {k: v for k, v in extracted.items() if k in referenced}
        verdict = policy.evaluate(scoped)
        status = str(verdict.get("status") or "unknown")
        failed = _failed_rules(verdict)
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
                    "status": "blocked" if status != "clear" and enforce == "block" else status,
                    "evidence_status": status,
                    "enforce": enforce,
                    "failed": failed,
                    "missing": verdict.get("next", []),
                }
            )
        if status != "clear" and enforce == "block":
            raise PolicyViolationError(tool_name, verdict)

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def _async_gated(*args: Any, **kwargs: Any) -> Any:
            _check(args, kwargs)
            return await fn(*args, **kwargs)

        return _async_gated

    @functools.wraps(fn)
    def _sync_gated(*args: Any, **kwargs: Any) -> Any:
        _check(args, kwargs)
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
    enforce: EnforceMode | Mapping[str, EnforceMode] = "block",
    facts: Callable[..., dict[str, Any]] | None = None,
    store: ExecutionStore | None = None,
    sink: Callable[[dict[str, Any]], Any] | None = None,
    sinks: Iterable[Callable[[dict[str, Any]], Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Any:
    """Wrap a function, tool list/dict, or framework agent in 1 line with kwarg overrides.

    Parameters
    ----------
    target:
        A Python callable, a list/tuple/dict of tools, a framework tool object
        (LangChain/LangGraph BaseTool, OpenAI Agents FunctionTool, CrewAI), or an
        agent object exposing ``.tools`` and/or ``.run`` / ``.invoke``.
    effect / effects / read / write / external / default_effect:
        Explicit side-effect overrides (exact names or glob patterns like ``"get_*"``).
        Unmatched tools stay fail-closed (``"unknown"``) during guarded replay unless
        ``default_effect="read"`` is explicitly requested.
    policy / enforce / facts:
        Optional deterministic ``Policy``, plain shorthand dict
        (``{"amount_cents": {"max": 500_000}, "kyc_status": "verified"}``), or
        ``{tool_pattern: Policy}`` mapping evaluated automatically before every non-read
        tool executes. ``enforce`` may be ``"block"`` (default), ``"alert"``, or a
        per-tool ``{tool_pattern: "block" | "alert"}`` mapping.
    store / sink / sinks:
        Optional local ``ExecutionStore`` and downstream log sinks (Datadog, OTLP,
        Langfuse, JSONL, HTTP webhook) for wrapped agent entrypoints and policy alerts.
    """
    if isinstance(enforce, str):
        if enforce not in ("block", "alert"):
            raise ValueError("enforce must be 'block' or 'alert'")
    elif isinstance(enforce, Mapping):
        for pat, mode in enforce.items():
            if mode not in ("block", "alert"):
                raise ValueError(f"enforce for {pat!r} must be 'block' or 'alert'")
    else:
        raise ValueError("enforce must be 'block', 'alert', or a {tool_pattern: mode} mapping")
    on_event = _compose_sinks(sink, sinks)
    kw = dict(
        kind=kind,
        effect=effect,
        effects=effects,
        read=read,
        write=write,
        external=external,
        default_effect=default_effect,
        policy=policy,
        enforce=enforce,
        facts=facts,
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
        setattr(agent_copy, "tools", wrap(agent_tools, policy=policy, enforce=enforce, facts=facts, sink=on_event, **{
            k: v for k, v in kw.items() if k not in ("policy", "enforce", "facts", "on_event")
        }))
        run_name = name or _tool_name(agent_copy)
        if store is not None or on_event is not None:
            for entry_attr in ("run", "invoke", "kickoff"):
                entry = getattr(agent_copy, entry_attr, None)
                if callable(entry):
                    setattr(
                        agent_copy,
                        entry_attr,
                        _wrap_entrypoint(
                            entry,
                            run_name=run_name,
                            store=store,
                            on_event=on_event,
                            metadata=metadata,
                        ),
                    )
        return agent_copy

    return _wrap_tool_object(target, name=name, **kw)
