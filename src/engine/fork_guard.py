"""Keeps a guarded fork from repeating real writes.

Python cannot say which fork a thread is working for: a worker that takes jobs from a queue
looks the same whoever queued the job. So the guard never tries to. While a guarded fork
runs, *no* labelled write runs anywhere in its process, and nothing that agent code does
can lift that. To keep this from hitting unrelated work, the fork must own its process:

- ``alone`` (default): run here, but only if no other thread or worker process is alive.
  Every thread that exists during the fork was then started by the fork.
- ``process``: run in a new Python process that is guarded from before its first import
  until it exits. Studio uses this, because it always has other threads.
- ``shared``: run here regardless. The caller accepts that unrelated labelled writes in
  this process are blocked, and that they mark the fork ``blocked``, until it ends.

See docs/validation.md for what this cannot stop.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
import pickle
import subprocess
import sys
import threading
from typing import TYPE_CHECKING, Any, Callable, Iterator, Literal
from weakref import WeakSet

if TYPE_CHECKING:
    from vitryc.execution import ExecutionStore, RunRecord, TraceSession

Isolation = Literal["alone", "process", "shared"]
ISOLATIONS = ("alone", "process", "shared")

_ENV = "VITRYC_GUARDED_FORK"
# Read once, at import, so agent code cannot lift it. Child processes inherit the variable.
_PROCESS_GUARDED = bool(os.environ.get(_ENV))

_LOCK = threading.Lock()
_ACTIVE: list[TraceSession] = []  # The guarded fork and any forks nested inside it.
_LEFT_BEHIND: WeakSet[threading.Thread] = WeakSet()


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
    """True when the current thread may be doing work for a guarded fork."""
    return _PROCESS_GUARDED or bool(_ACTIVE) or threading.current_thread() in _LEFT_BEHIND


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


def _others_alive() -> list[str]:
    """Threads and worker processes that could be doing work unrelated to this fork."""
    me = threading.current_thread()
    threads = threading.enumerate()
    found = [t.name for t in threads if t is not me]
    known = {t.ident for t in threads}  # Threads started with _thread have no name.
    found += [f"thread {ident}" for ident in sys._current_frames() if ident not in known]
    multiprocessing = sys.modules.get("multiprocessing")
    if multiprocessing is not None:
        found += [p.name for p in multiprocessing.active_children()]
    return found


def _no_worker_processes(self: Any) -> None:
    message = (
        "A guarded fork cannot start worker processes, because the write guard might not "
        "reach them. Use threads, or give this step an override."
    )
    note_blocked(message)
    raise ForkUnavailable(message)


_start_process: Any = None
_shared = False  # Whether the outermost active fork lets unrelated work run beside it.


@contextmanager
def guarded(session: TraceSession, isolation: Isolation) -> Iterator[None]:
    """Forbid labelled writes in this whole process while ``session`` runs."""
    global _shared, _start_process
    from multiprocessing.process import BaseProcess

    from vitryc.execution import current_session

    with _LOCK:
        outermost = not _ACTIVE
        # A fork started inside another is covered by it. Beside a shared fork, though, this
        # may be unrelated work, so it has to meet the same condition as any other.
        if outermost or (_shared and current_session() not in _ACTIVE):
            others = [] if isolation == "shared" or _PROCESS_GUARDED else _others_alive()
            if others:
                raise ForkUnavailable(
                    f"Other work is alive in this process ({', '.join(others[:5])}), so a fork "
                    "here could block its writes. Use isolation='process' to run the fork in "
                    "its own process, or isolation='shared' to accept that."
                )
        if outermost:
            before = set(threading.enumerate())
            _shared = isolation == "shared"
            _start_process = BaseProcess.start
            BaseProcess.start = _no_worker_processes  # type: ignore[method-assign]
        _ACTIVE.append(session)
    try:
        yield
    finally:
        with _LOCK:
            if outermost and isolation == "alone":
                # Threads the fork left running still belong to it, so they never get to write.
                # A shared fork can't tell them from unrelated threads started meanwhile.
                _LEFT_BEHIND.update(t for t in threading.enumerate() if t not in before)
                _ACTIVE.clear()  # Nested forks still running are in those threads.
            elif session in _ACTIVE:
                _ACTIVE.remove(session)
            if not _ACTIVE:
                BaseProcess.start = _start_process  # type: ignore[method-assign]


# --- isolation="process" ----------------------------------------------------------------

_BOOT = (
    "import json, sys; sys.path[:] = json.loads(sys.argv[1]); "
    "from vitryc.fork_guard import _child; _child()"
)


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

    try:
        job = pickle.dumps((source, fork_seq, agent_fn, overrides, redact))
    except Exception as exc:
        raise ForkUnavailable(
            "A fork in its own process needs an agent (and redact function) that can be "
            f"imported: at the top level of a module, not a closure or lambda ({exc})"
        ) from exc
    done = subprocess.run(
        [
            sys.executable,
            *(["-B"] if sys.dont_write_bytecode else []),
            "-c",
            _BOOT,
            json.dumps([str(p) for p in sys.path]),
        ],
        input=job,
        stdout=subprocess.PIPE,
        env={**os.environ, _ENV: "1"},
        check=False,
    )
    if not done.stdout:
        raise ForkUnavailable(
            f"The fork's process stopped (exit code {done.returncode}) without a result. "
            "Nothing was recorded."
        )
    # JSON, not pickle: rebuilding the agent's objects here would run its code unguarded.
    refused, saved, events, error = json.loads(done.stdout)
    if refused:
        raise ForkUnavailable(
            f"The fork's process could not import the agent ({refused}). Define it at the top "
            "level of an importable module, not in __main__ or a notebook."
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
