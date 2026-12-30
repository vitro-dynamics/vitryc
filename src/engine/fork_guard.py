"""Stops a guarded fork from repeating real writes.

A fork runs in a new Python process. That process is guarded from before its first import
until it exits: a function wrapped with ``@vitryc.tool`` does not run there unless it is
labelled ``read``. This is not a sandbox. Code that is not wrapped can do anything, and so
can a program the agent starts without the guard's environment variable.

``unsafe_in_process`` runs the fork in the caller's process instead. Python cannot say which
fork a thread is working for, so every tool not labelled ``read`` is refused in the whole process meanwhile,
and work that starts earlier or ends later can get past. It is a convenience for notebooks
and closures, not a safety boundary.

docs/validation.md says exactly what is and isn't covered.
"""

from __future__ import annotations

from contextlib import contextmanager, suppress
import json
import os
import pickle
import signal
import subprocess
import sys
import threading
from typing import TYPE_CHECKING, Any, Callable, Iterator

if TYPE_CHECKING:
    from vitryc.execution import ExecutionStore, RunRecord, TraceSession

_ENV = "VITRYC_GUARDED_FORK"
# Read once, at import, so agent code cannot lift it. Child processes inherit the variable.
_PROCESS_GUARDED = bool(os.environ.get(_ENV))

_LOCK = threading.Lock()
_ACTIVE: list[TraceSession] = []  # Guarded forks running in this process.


class SideEffectBlocked(RuntimeError):
    """Raised when a forked replay attempts a live write/external tool call."""

    def __init__(self, tool_name: str, span_name: str, effect: str = "write") -> None:
        self.tool_name = tool_name
        self.span_name = span_name
        self.effect = effect
        super().__init__(
            f"Blocked tool '{tool_name}' during forked replay (span '{span_name}'): it has no "
            "effect label. Add effect='read' if it is safe to repeat, or 'write' if it is not."
            if effect == "unknown"
            else f"Blocked live side-effecting tool '{tool_name}' during forked replay "
            f"(span '{span_name}'). Pass allow_side_effects=True or provide a mock override."
        )

    def __reduce__(self) -> Any:
        # The default rebuilds from the message alone, which would break process pools.
        return type(self), (self.tool_name, self.span_name, self.effect)


class ForkUnavailable(RuntimeError):
    """The fork was not run, or gave no result, because it could not be guarded safely."""


def writes_forbidden() -> bool:
    """True in a fork's own process, and while any guarded fork runs in this one."""
    return _PROCESS_GUARDED or bool(_ACTIVE)


def note_blocked(message: str) -> None:
    """Record a blocked write on the running fork, even if the agent hides the exception."""
    with _LOCK:
        for session in _ACTIVE:
            session._hidden_block = message


def refuse_write(name: str, effect: str) -> None:
    """Block a labelled write that runs outside any session."""
    if effect != "read" and writes_forbidden():
        blocked = SideEffectBlocked(name, name, effect)
        note_blocked(str(blocked))
        raise blocked


def _no_worker_processes(self: Any) -> None:
    message = (
        "A guarded fork cannot start worker processes, because the write guard might not "
        "reach them. Use threads, or give this step an override."
    )
    note_blocked(message)
    raise ForkUnavailable(message)


_start_process: Any = None


@contextmanager
def guarded(session: TraceSession) -> Iterator[None]:
    """Refuse tools not labelled ``read`` and new worker processes here while ``session`` runs."""
    global _start_process
    from multiprocessing.process import BaseProcess

    with _LOCK:
        if not _ACTIVE:
            _start_process = BaseProcess.start
            BaseProcess.start = _no_worker_processes  # type: ignore[method-assign]
        _ACTIVE.append(session)
    try:
        yield
    finally:
        with _LOCK:
            _ACTIVE.remove(session)
            if not _ACTIVE:
                BaseProcess.start = _start_process  # type: ignore[method-assign]


# --- A fork's own process ---------------------------------------------------------------

_BOOT = (
    "import json, sys; sys.path[:] = json.loads(sys.argv[1]); "
    "from vitryc.fork_guard import _child; _child()"
)


_TIMEOUT_ENV = "VITRYC_FORK_TIMEOUT_SECONDS"
_TIMEOUT = 600.0  # Seconds, including the time to start Python and import the agent.
_GRACE = 2.0  # Seconds to clean up after SIGTERM, before SIGKILL.


def _timeout() -> float:
    raw = os.environ.get(_TIMEOUT_ENV)
    if raw is None:
        return _TIMEOUT
    try:
        seconds = float(raw)
    except ValueError:
        seconds = 0
    if not 0 < seconds <= 86400:  # Also false for nan.
        raise ForkUnavailable(
            f"{_TIMEOUT_ENV} must be a number of seconds above 0 and up to 86400. "
            "The fork was not started."
        )
    return seconds


def _stop(process: subprocess.Popen[bytes]) -> None:
    """End a fork's process and everything still in its process group, then reap it."""
    group = hasattr(os, "killpg")  # Not on Windows, where only the process itself is ended.
    try:
        if group:
            with suppress(OSError):  # Already gone.
                os.killpg(process.pid, signal.SIGTERM)
            with suppress(subprocess.TimeoutExpired):
                process.wait(_GRACE)
    finally:
        if group:
            with suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
        process.kill()
        process.wait()


def run_in_own_process(
    store: ExecutionStore,
    source: RunRecord,
    fork_seq: int,
    *,
    agent_fn: Callable[[], Any],
    overrides: dict[str, Any],
    redact: Callable[[Any], Any] | None,
    on_event: Callable[[dict[str, Any]], None] | None,
) -> RunRecord:
    """Run a guarded fork in a new process, then save its result here."""
    from vitryc.execution import RunRecord, SpanRecord, _replayed_error

    timeout = _timeout()
    try:
        job = pickle.dumps((source, fork_seq, agent_fn, overrides, redact))
    except Exception as exc:
        raise ForkUnavailable(
            "A fork runs in its own process, so the agent (and redact function) must be "
            f"importable: at the top level of a module, not a closure or lambda ({exc}). "
            "See unsafe_in_process in docs/validation.md if that is not possible."
        ) from exc
    with subprocess.Popen(
        [
            sys.executable,
            *(["-B"] if sys.dont_write_bytecode else []),
            "-c",
            _BOOT,
            json.dumps([str(p) for p in sys.path]),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, _ENV: "1"},
        start_new_session=True,  # So that _stop also reaches what the agent started.
    ) as process:
        try:
            output, _ = process.communicate(job, timeout=timeout)
        except subprocess.TimeoutExpired:
            _stop(process)
            raise ForkUnavailable(
                f"The fork did not finish within {timeout:g} seconds and was stopped. Nothing was "
                "recorded, but calls it had already made are not undone. "
                f"Set {_TIMEOUT_ENV} to allow more time."
            ) from None
        except BaseException:  # Ctrl-C no longer reaches the new session by itself.
            _stop(process)
            raise
    if not output:
        raise ForkUnavailable(
            f"The fork's process stopped (exit code {process.returncode}) without a result. "
            "Nothing was recorded."
        )
    # JSON, not pickle: rebuilding the agent's objects here would run its code unguarded.
    refused, saved, events, error = json.loads(output)
    if refused:
        raise ForkUnavailable(
            f"The fork's process could not load the agent ({refused}). If it was not found, "
            "define it at the top level of an importable module, not in the script you run or a "
            "notebook. If it was blocked, move that work out of the code that runs on import."
        )
    if saved is not None:
        run = RunRecord(**{**saved, "spans": [SpanRecord(**s) for s in saved["spans"]]})
        store.save_run(run)
    if on_event is not None:
        for event in events:
            on_event(event)
    if error is not None:
        raise _replayed_error(source.name, error)
    return run


def _child() -> None:
    """Entry point of a fork's own process. The guard is already on: see ``_ENV``."""
    assert _PROCESS_GUARDED
    # Unwind when stopped, so temporary folders are removed.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    result = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # Anything the agent prints goes to stderr, not into the result.
    if hasattr(os, "register_at_fork"):  # A child the agent forks must not hold the pipe open.
        os.register_at_fork(after_in_child=result.close)
    from vitryc.execution import ExecutionStore, fork_run

    from multiprocessing.process import BaseProcess

    # For good, not just during the fork: imports and cleanup code run here too.
    BaseProcess.start = _no_worker_processes  # type: ignore[method-assign]
    refused = saved = error = None
    events: list[dict[str, Any]] = []
    try:
        source, fork_seq, agent_fn, overrides, redact = pickle.load(sys.stdin.buffer)
    except Exception as exc:
        refused = f"{type(exc).__name__}: {exc}"
    else:
        store = ExecutionStore(":memory:")
        source.parent_run_id = None  # Its own parent run is not in this store.
        store.save_run(source)
        try:
            fork_run(
                store,
                source.id,
                from_span=fork_seq,
                agent_fn=agent_fn,
                overrides=overrides,
                redact=redact,
                on_event=events.append,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        run = store.get_run(events[0]["run_id"]) if events else None
        saved = run.to_dict() if run is not None else None
    result.write(json.dumps((refused, saved, events, error), default=repr).encode())
    result.close()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)  # Threads the agent left running end here, with the fork.
