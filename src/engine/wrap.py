"""1-line drop-in wrapper for Python agent frameworks, tool lists, dicts, and functions.

Zero external framework dependencies: duck-types plain functions, LangChain/LangGraph
BaseTool objects, OpenAI Agents SDK FunctionTool/Agent objects, CrewAI tools, and
Pydantic AI toolsets while preserving Vitryc's fail-closed write guard.

Examples::

    # 1. Single function override
    fetch_order = vitryc.wrap(fetch_order, effect="read")
    issue_refund = vitryc.wrap(issue_refund, effect="write")

    # 2. Wrap an entire tool list or dict in 1 line with glob/name overrides
    tools = vitryc.wrap(
        [get_order, read_policy, issue_refund, send_email],
        read=["get_*", "read_*"],
        write=["issue_*"],
        external=["send_*"],
    )

    # 3. Wrap a framework Agent (OpenAI Agents / CrewAI / LangGraph / custom) + connect log sinks
    agent = vitryc.wrap(
        agent,
        read=["lookup_*", "fetch_*"],
        write=["refund_*", "deploy_*"],
        store=store,
        sinks=[datadog_sink, otlp_sink],
    )
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from copy import copy
from fnmatch import fnmatchcase
import inspect
from typing import Any

from vitryc.execution import (
    EFFECTS,
    EffectKind,
    ExecutionStore,
    SpanKind,
    current_session,
    tool,
    trace,
)
from vitryc.sinks import MultiSink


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

    # 1. Plain Python function / async function / callable without framework tool slots
    if inspect.isfunction(obj) or inspect.ismethod(obj):
        return tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(obj)

    # 2. Framework tool object (LangChain/LangGraph BaseTool, OpenAI Agents FunctionTool, CrewAI)
    cloned = copy(obj)
    wrapped_any = False

    # OpenAI Agents SDK FunctionTool: `on_invoke_tool(ctx, args_json)`
    if callable(getattr(cloned, "on_invoke_tool", None)):
        setattr(
            cloned,
            "on_invoke_tool",
            tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                getattr(cloned, "on_invoke_tool")
            ),
        )
        wrapped_any = True

    # LangChain StructuredTool / Tool: `.func` and/or `.coroutine`
    if callable(getattr(cloned, "func", None)):
        setattr(
            cloned,
            "func",
            tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                getattr(cloned, "func")
            ),
        )
        wrapped_any = True
    if callable(getattr(cloned, "coroutine", None)):
        setattr(
            cloned,
            "coroutine",
            tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                getattr(cloned, "coroutine")
            ),
        )
        wrapped_any = True

    # CrewAI / custom BaseTool subclass implementing `_run` / `_arun`
    if not wrapped_any and callable(getattr(cloned, "_run", None)):
        setattr(
            cloned,
            "_run",
            tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                getattr(cloned, "_run")
            ),
        )
        if callable(getattr(cloned, "_arun", None)):
            setattr(
                cloned,
                "_arun",
                tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                    getattr(cloned, "_arun")
                ),
            )
        wrapped_any = True

    # Generic `.run` or `.invoke` tool object (only if not already wrapped above)
    if not wrapped_any:
        if callable(getattr(cloned, "invoke", None)):
            setattr(
                cloned,
                "invoke",
                tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(
                    getattr(cloned, "invoke")
                ),
            )
            wrapped_any = True
        elif callable(obj):
            return tool(name=resolved_name, kind=resolved_kind, effect=resolved_effect)(obj)

    return cloned if wrapped_any else obj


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
    store / sink / sinks:
        Optional local ``ExecutionStore`` and downstream log sinks (Datadog, OTLP,
        Langfuse, JSONL, HTTP webhook) for wrapped agent entrypoints.
    """
    kw = dict(
        kind=kind,
        effect=effect,
        effects=effects,
        read=read,
        write=write,
        external=external,
        default_effect=default_effect,
    )

    # 1. Dict of {tool_name: tool_fn_or_obj}
    if isinstance(target, Mapping):
        return {
            k: _wrap_tool_object(v, name=str(k), **kw)
            for k, v in target.items()
        }

    # 2. List or tuple of tools
    if isinstance(target, (list, tuple)):
        wrapped_items = [_wrap_tool_object(item, **kw) for item in target]
        return tuple(wrapped_items) if isinstance(target, tuple) else wrapped_items

    # 3. Agent container object exposing `.tools` (OpenAI Agents SDK, CrewAI, Pydantic AI, custom)
    if hasattr(target, "tools") and isinstance(getattr(target, "tools"), (list, tuple, Mapping)):
        agent_copy = copy(target)
        agent_tools = getattr(agent_copy, "tools")
        setattr(agent_copy, "tools", wrap(agent_tools, **kw))
        on_event = _compose_sinks(sink, sinks)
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

    # 4. Single callable or framework tool object
    return _wrap_tool_object(target, name=name, **kw)
