"""LangChain and LangGraph callbacks for metadata-only captures.

Importing this module needs only the standard library. observe_langchain() loads langchain-core.
Callbacks receive prompts, tool input, outputs and errors; none of these are kept. Nothing is sent.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from importlib import import_module
import sys
from threading import Lock
from typing import Any, ContextManager, Iterator, Optional

from vitryc.capture import Capture, Kind, Run, Span, _label, observe


def _handler_base() -> Any:
    try:
        return import_module("langchain_core.callbacks").BaseCallbackHandler
    except ModuleNotFoundError as error:
        raise ImportError(
            "Install langchain-core to capture LangChain or LangGraph runs"
        ) from error


def _control_flow(error: object) -> bool:
    # LangGraph raises these to pause or route a graph. Never import it only to check.
    signal = getattr(sys.modules.get("langgraph.errors"), "GraphBubbleUp", None)
    return isinstance(signal, type) and isinstance(error, signal)


class LangChainCapture:
    """Pass callbacks to one invocation, then export() after the outer block closes."""

    def __init__(self, run: Run, labels: Mapping[str, str]) -> None:
        self._labels = {name: _label(label) for name, label in labels.items()}
        self._run = run
        self._lock = Lock()  # Parallel branches call back from worker threads.
        self._open: dict[object, tuple[ContextManager[Span], Span]] = {}
        self._count = 0
        self._overflow = False
        self._closed = False
        handler = type("VitrycCallbackHandler", (_Events, _handler_base()), {})
        self.callbacks: list[Any] = [handler(self)]

    def _begin(self, key: object, name: object, kind: Kind) -> None:
        with self._lock:
            if self._closed or key in self._open:
                return
            label = self._labels.get(name) if isinstance(name, str) else None
            context = self._run.span(label or f"{kind}-{self._count + 1}", kind=kind)
            try:
                span = context.__enter__()
            except ValueError:
                # Never disturb the host. export() refuses a truncated capture.
                self._overflow = True
                return
            self._count += 1
            self._open[key] = context, span

    def _end(self, key: object, *, failed: bool = False, message: object = None) -> None:
        with self._lock:
            opened = self._open.pop(key, None)
            if opened is None:
                return
            context, span = opened
            if message is not None:
                try:
                    span.langchain(message)
                except ValueError:
                    pass  # Missing or malformed usage stays unknown, not zero.
            if failed:
                span.fail()
            context.__exit__(None, None, None)

    def _close(self) -> None:
        with self._lock:
            self._closed = True
            unfinished = list(self._open)
        for key in unfinished:
            self._end(key, failed=True)

    def export(self) -> Capture:
        """Return the validated capture. Refuse empty, unfinished or truncated runs."""
        if self._overflow:
            raise ValueError("At most 256 spans per run")
        return self._run.export()


class _Events:
    """Callback methods, mixed into BaseCallbackHandler once langchain-core is loaded."""

    run_inline = True  # Keep async callbacks in order and on the event loop.

    def __init__(self, capture: LangChainCapture) -> None:
        self._capture = capture

    def _start(self, kind: Kind, serialized: object, run_id: object, name: object) -> None:
        if name is None and isinstance(serialized, Mapping):
            name = serialized.get("name")
        self._capture._begin(run_id, name, kind)

    def _error(self, error: object, run_id: object) -> None:
        self._capture._end(run_id, failed=not _control_flow(error))

    def on_chain_start(
        self, serialized: Any, inputs: Any, *, run_id: Any, name: Any = None, **_: Any
    ) -> None:
        self._start("step", serialized, run_id, name)

    def on_chain_end(self, outputs: Any, *, run_id: Any, **_: Any) -> None:
        self._capture._end(run_id)

    def on_chain_error(self, error: BaseException, *, run_id: Any, **_: Any) -> None:
        self._error(error, run_id)

    def on_retriever_start(
        self, serialized: Any, query: str, *, run_id: Any, name: Any = None, **_: Any
    ) -> None:
        self._start("step", serialized, run_id, name)

    def on_retriever_end(self, documents: Any, *, run_id: Any, **_: Any) -> None:
        self._capture._end(run_id)

    def on_retriever_error(self, error: BaseException, *, run_id: Any, **_: Any) -> None:
        self._error(error, run_id)

    def on_tool_start(
        self, serialized: Any, input_str: str, *, run_id: Any, name: Any = None, **_: Any
    ) -> None:
        self._start("tool", serialized, run_id, name)

    def on_tool_end(self, output: Any, *, run_id: Any, **_: Any) -> None:
        # ToolMessage reports a handled failure in status. Its content is not read.
        self._capture._end(run_id, failed=getattr(output, "status", None) == "error")

    def on_tool_error(self, error: BaseException, *, run_id: Any, **_: Any) -> None:
        self._error(error, run_id)

    def on_chat_model_start(
        self, serialized: Any, messages: Any, *, run_id: Any, name: Any = None, **_: Any
    ) -> None:
        self._start("model", serialized, run_id, name)

    def on_llm_start(
        self, serialized: Any, prompts: Any, *, run_id: Any, name: Any = None, **_: Any
    ) -> None:
        self._start("model", serialized, run_id, name)

    def on_llm_end(self, response: Any, *, run_id: Any, **_: Any) -> None:
        # Attribute usage only when there is exactly one candidate message.
        rows = getattr(response, "generations", None) or []
        only = rows[0][0] if len(rows) == 1 and len(rows[0]) == 1 else None
        self._capture._end(run_id, message=getattr(only, "message", None))

    def on_llm_error(self, error: BaseException, *, run_id: Any, **_: Any) -> None:
        self._error(error, run_id)


@contextmanager
def observe_langchain(
    run: str, *, source: str, labels: Optional[Mapping[str, str]] = None
) -> Iterator[LangChainCapture]:
    """Observe one invocation. Map runnable names to stored labels; others become kind-N."""
    with observe(run, source=source) as observation:
        capture = LangChainCapture(observation, labels or {})
        try:
            yield capture
        finally:
            capture._close()
