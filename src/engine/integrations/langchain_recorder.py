"""Full-payload LangChain / LangGraph callback recorder feeding ``TraceSession``."""

from __future__ import annotations

import importlib
from typing import Any

from vitryc.execution import SpanRecord, TraceSession


def _plain(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        try:
            return _plain(obj.model_dump())
        except Exception:
            pass
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        try:
            return _plain(obj.to_dict())
        except Exception:
            pass
    if hasattr(obj, "__dict__"):
        return {k: _plain(v) for k, v in vars(obj).items() if not k.startswith("_") and not callable(v)}
    return repr(obj)


def _usage(plain: Any) -> dict[str, int]:
    if not isinstance(plain, dict):
        return {"input_tokens": 0, "output_tokens": 0}
    usage = plain.get("usage") or plain.get("usage_metadata")
    if not isinstance(usage, dict):
        return {"input_tokens": 0, "output_tokens": 0}
    in_tok = usage.get("input_tokens") or usage.get("prompt_tokens") or usage.get("prompt_token_count") or 0
    out_tok = usage.get("output_tokens") or usage.get("completion_tokens") or usage.get("candidates_token_count") or 0
    return {
        "input_tokens": int(in_tok) if type(in_tok) is int and in_tok >= 0 else 0,
        "output_tokens": int(out_tok) if type(out_tok) is int and out_tok >= 0 else 0,
    }


class DevToolsLangChainRecorder:
    """Full-payload LangChain / LangGraph callback recorder feeding ``TraceSession``."""

    def __init__(self, session: TraceSession) -> None:
        self.session = session
        self._pending: dict[str, dict[str, Any]] = {}

    def _begin(
        self,
        run_id: Any,
        *,
        name: str,
        kind: str,
        payload: Any = None,
        context: Any = None,
        model: str | None = None,
        parent_run_id: Any = None,
    ) -> None:
        key = str(run_id)
        seq = self.session._next_seq
        self.session._next_seq += 1
        self._pending[key] = {
            "seq": seq,
            "name": name,
            "kind": kind,
            "input": payload,
            "context": context,
            "model": model,
            "parent_id": str(parent_run_id) if parent_run_id else None,
        }

    def _finish(
        self,
        run_id: Any,
        *,
        output: Any = None,
        error: str | None = None,
        usage: dict[str, int] | None = None,
    ) -> None:
        meta = self._pending.pop(str(run_id), None)
        if meta is None:
            return
        in_tok = (usage or {}).get("input_tokens", 0)
        out_tok = (usage or {}).get("output_tokens", 0)
        span = SpanRecord(
            id=str(run_id),
            run_id=self.session.run.id,
            seq=meta["seq"],
            parent_id=meta["parent_id"],
            name=meta["name"],
            kind=meta["kind"],
            effect="read",
            status="error" if error else "ok",
            model=meta["model"],
            input=self.session.redact(_plain(meta["input"])),
            output=self.session.redact(_plain(output)),
            context=self.session.redact(_plain(meta["context"])),
            error=error,
            input_tokens=in_tok,
            output_tokens=out_tok,
        )
        self.session.run.spans.append(span)
        self.session._emit("span.completed" if not error else "span.error", span.to_dict())

    def on_chain_start(
        self, serialized: dict[str, Any] | None, inputs: Any, *, run_id: Any, parent_run_id: Any = None, **kwargs: Any
    ) -> None:
        name = kwargs.get("name") or (serialized or {}).get("name") or "graph.node"
        self._begin(run_id, name=str(name), kind="agent", payload=inputs, parent_run_id=parent_run_id)

    def on_chain_end(self, outputs: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, output=outputs)

    def on_chain_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, error=f"{type(error).__name__}: {error}")

    def on_chat_model_start(
        self, serialized: dict[str, Any] | None, messages: Any, *, run_id: Any, parent_run_id: Any = None, **kwargs: Any
    ) -> None:
        inv = kwargs.get("invocation_params") or {}
        model = inv.get("model") or inv.get("model_name") or (serialized or {}).get("name")
        self._begin(
            run_id,
            name=f"llm:{model or 'chat'}",
            kind="model",
            payload={"messages": messages, "params": inv},
            context=messages,
            model=str(model) if model else None,
            parent_run_id=parent_run_id,
        )

    def on_llm_start(
        self, serialized: dict[str, Any] | None, prompts: list[str], *, run_id: Any, parent_run_id: Any = None, **kwargs: Any
    ) -> None:
        inv = kwargs.get("invocation_params") or {}
        model = inv.get("model") or (serialized or {}).get("name")
        self._begin(
            run_id,
            name=f"llm:{model or 'completion'}",
            kind="model",
            payload={"prompts": prompts, "params": inv},
            context=prompts,
            model=str(model) if model else None,
            parent_run_id=parent_run_id,
        )

    def on_llm_end(self, response: Any, *, run_id: Any, **kwargs: Any) -> None:
        plain = _plain(response)
        usage = _usage(plain)
        if usage["input_tokens"] == 0 and isinstance(plain, dict):
            llm_out = plain.get("llm_output") or {}
            if isinstance(llm_out, dict):
                usage = _usage({"usage": llm_out.get("token_usage") or llm_out.get("usage")})
        self._finish(run_id, output=plain, usage=usage)

    def on_llm_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, error=f"{type(error).__name__}: {error}")

    def on_tool_start(
        self, serialized: dict[str, Any] | None, input_str: Any, *, run_id: Any, parent_run_id: Any = None, **kwargs: Any
    ) -> None:
        name = kwargs.get("name") or (serialized or {}).get("name") or "tool"
        self._begin(
            run_id,
            name=str(name),
            kind="tool",
            payload=kwargs.get("inputs", input_str),
            parent_run_id=parent_run_id,
        )

    def on_tool_end(self, output: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, output=output)

    def on_tool_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, error=f"{type(error).__name__}: {error}")

    def on_retriever_start(
        self, serialized: dict[str, Any] | None, query: str, *, run_id: Any, parent_run_id: Any = None, **kwargs: Any
    ) -> None:
        name = kwargs.get("name") or (serialized or {}).get("name") or "retriever"
        self._begin(
            run_id,
            name=str(name),
            kind="retrieval",
            payload={"query": query},
            parent_run_id=parent_run_id,
        )

    def on_retriever_end(self, documents: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, output={"documents": _plain(documents)})

    def on_retriever_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, error=f"{type(error).__name__}: {error}")

    def as_callback(self) -> Any:
        """Wrap this recorder in a real ``BaseCallbackHandler`` if ``langchain_core`` is installed."""
        base_mod = importlib.import_module("langchain_core.callbacks")
        base_cls = base_mod.BaseCallbackHandler
        recorder = self

        class _Bridge(base_cls):  # type: ignore[valid-type, misc]
            run_inline = True

            def on_chain_start(self, *a: Any, **kw: Any) -> None:
                recorder.on_chain_start(*a, **kw)

            def on_chain_end(self, *a: Any, **kw: Any) -> None:
                recorder.on_chain_end(*a, **kw)

            def on_chain_error(self, *a: Any, **kw: Any) -> None:
                recorder.on_chain_error(*a, **kw)

            def on_chat_model_start(self, *a: Any, **kw: Any) -> None:
                recorder.on_chat_model_start(*a, **kw)

            def on_llm_start(self, *a: Any, **kw: Any) -> None:
                recorder.on_llm_start(*a, **kw)

            def on_llm_end(self, *a: Any, **kw: Any) -> None:
                recorder.on_llm_end(*a, **kw)

            def on_llm_error(self, *a: Any, **kw: Any) -> None:
                recorder.on_llm_error(*a, **kw)

            def on_tool_start(self, *a: Any, **kw: Any) -> None:
                recorder.on_tool_start(*a, **kw)

            def on_tool_end(self, *a: Any, **kw: Any) -> None:
                recorder.on_tool_end(*a, **kw)

            def on_tool_error(self, *a: Any, **kw: Any) -> None:
                recorder.on_tool_error(*a, **kw)

            def on_retriever_start(self, *a: Any, **kw: Any) -> None:
                recorder.on_retriever_start(*a, **kw)

            def on_retriever_end(self, *a: Any, **kw: Any) -> None:
                recorder.on_retriever_end(*a, **kw)

            def on_retriever_error(self, *a: Any, **kw: Any) -> None:
                recorder.on_retriever_error(*a, **kw)

        return _Bridge()
