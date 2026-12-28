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
    known = {t.ident for t in threads}
    found += [f"thread {ident}" for ident in sys._current_frames() if ident not in known]
    multiprocessing = sys.modules.get("multiprocessing")
    if multiprocessing is not None:
        found += [p.name for p in multiprocessing.active_children()]
    return found


def _no_worker_processes(self: Any) -> None:
    message = (
        "A fork running in this process cannot start worker processes, because the write "
        "guard would not reach them. Use fork_run(..., isolation='process')."
    )
    note_blocked(message)
    raise ForkUnavailable(message)


_before: set[threading.Thread] = set()
_start_process: Any = None


@contextmanager
def guarded(session: TraceSession, isolation: Isolation) -> Iterator[None]:
    """Forbid labelled writes in this whole process while ``session`` runs."""
    global _before, _start_process
    from multiprocessing.process import BaseProcess

    with _LOCK:
        if not _ACTIVE:  # Otherwise this fork is nested, and the process is already guarded.
            others = [] if isolation == "shared" or _PROCESS_GUARDED else _others_alive()
            if others:
                raise ForkUnavailable(
                    f"Other work is alive in this process ({', '.join(others[:5])}), so a fork "
                    "here could block its writes. Use isolation='process' to run the fork in "
                    "its own process, or isolation='shared' to accept that."
                )
            _before = set(threading.enumerate())
            _start_process = BaseProcess.start
            if not _PROCESS_GUARDED:  # There, worker processes inherit the guard.
                BaseProcess.start = _no_worker_processes  # type: ignore[method-assign]
        _ACTIVE.append(session)
    try:
        yield
    finally:
        with _LOCK:
            if len(_ACTIVE) == 1:
                BaseProcess.start = _start_process  # type: ignore[method-assign]
                # Threads the fork left running still belong to it, so they never get to write.
                _LEFT_BEHIND.update(t for t in threading.enumerate() if t not in _before)
            _ACTIVE.remove(session)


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
    from vitryc.execution import ReplayedStepError

    try:
        job = pickle.dumps((source, fork_seq, agent_fn, overrides, redact))
    except Exception as exc:
        raise ForkUnavailable(
            "A fork in its own process needs an agent that can be imported: a function at "
            f"the top level of a module, not a closure or lambda ({exc})"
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
    refused, run, events, error, error_text = pickle.loads(done.stdout)
    if refused:
        raise ForkUnavailable(
            f"The fork's process could not import the agent ({refused}). Define it at the top "
            "level of an importable module, not in __main__ or a notebook."
        )
    if run is not None:
        store.save_run(run)
    if on_event is not None:
        for event in events:
            on_event(event)
    if error_text is not None:
        try:
            raised = pickle.loads(error)
        except Exception:
            raised = ReplayedStepError(error_text)
        raise raised
    assert run is not None
    return run


def _child() -> None:
    """Entry point of a fork's own process. The guard is already on: see ``_ENV``."""
    assert _PROCESS_GUARDED
    result = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # Anything the agent prints goes to stderr, not into the result.
    from vitryc.execution import ExecutionStore, fork_run

    refused = run = error = error_text = None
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
            error_text = f"{type(exc).__name__}: {exc}"
            try:
                error = pickle.dumps(exc)
            except Exception:
                pass  # The parent falls back to the text.
        if events:
            run = store.get_run(events[0]["run_id"])
    result.write(pickle.dumps((refused, run, events, error, error_text)))
    result.close()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)  # Threads the agent left running end here, with the fork.
