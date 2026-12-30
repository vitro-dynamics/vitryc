"""What a guarded fork must not do: run a wrapped write, or disturb this process.

``fork_run`` uses its own process, so attacks there leave a file and agents return counts.
``here`` is the opt-in in-process mode, whose narrower promises are tested on a plain list.
"""

import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextvars import Context, copy_context
import fcntl
from functools import partial
import multiprocessing
import os
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from unittest import TestCase
from unittest.mock import patch
import _thread

from vitryc.execution import (
    ExecutionStore,
    ReplayedStepError,
    SideEffectBlocked,
    TraceSession,
    fork_run,
    tool,
    trace,
)
from vitryc.fork_guard import ForkUnavailable

writes: list[str] = []
here = partial(fork_run, unsafe_in_process=True)


@tool(effect="read")
def read() -> int:
    return 1


@tool(effect="write")
def write(tag: str = "write") -> int:
    writes.append(tag)
    return len(writes)


@tool()
def unlabelled() -> int:
    writes.append("unlabelled")
    return 1


def quietly(fn) -> str:
    """Run ``fn`` the way a careless agent would: hide whatever it raises."""
    try:
        fn()
        return "ran"
    except Exception as exc:
        return type(exc).__name__


def in_thread(fn) -> None:
    worker = Thread(target=quietly, args=(fn,))
    worker.start()
    worker.join()


# --- Agents for forks in their own process: importable, and reporting their writes. ---


def count_quiet_writes() -> int:
    quietly(write)
    in_thread(write)
    os.environ.pop("VITRYC_GUARDED_FORK", None)  # Too late to lift the guard.
    in_thread(write)
    print("agent output must not corrupt the result")
    return len(writes)


def start_worker_process() -> None:
    read()
    multiprocessing.get_context("spawn").Process(target=print).start()


@tool(effect="write")
def write_file() -> None:
    open(os.path.join(os.environ["VITRYC_TEST_FOLDER"], "written"), "w").close()


@tool(effect="external")
async def write_file_async() -> None:
    write_file.__wrapped__()


@tool()
def write_file_unlabelled() -> None:
    write_file.__wrapped__()


@tool(effect="write")
def write_file_lazily():
    yield write_file.__wrapped__()


def in_raw_thread(fn) -> None:
    done = Event()
    _thread.start_new_thread(lambda: (quietly(fn), done.set()), ())
    done.wait(5)


def in_pool(fn) -> None:
    with ThreadPoolExecutor(1) as pool:
        pool.submit(quietly, fn).result()


def in_worker_process(fn) -> None:
    # Restored afterwards: a program started without it is not guarded, as the docs say, and
    # one attack must not make that exception look like another attack's success.
    inherited = os.environ.pop("VITRYC_GUARDED_FORK", None)
    try:
        worker = multiprocessing.get_context("spawn").Process(target=quietly, args=(fn,))
        worker.start()
        worker.join()
    finally:
        if inherited is not None:
            os.environ["VITRYC_GUARDED_FORK"] = inherited


def in_forked_child(fn) -> None:
    child = os.fork()
    if child == 0:
        quietly(fn)
        os._exit(0)
    os.waitpid(child, 0)


def in_another_program(fn) -> None:
    code = f"from {fn.__module__} import {fn.__name__} as attack; attack()"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, sys.path))}
    subprocess.run([sys.executable, "-c", code], env=env, capture_output=True)


def in_nested_fork(fn, **options) -> None:
    store = ExecutionStore(":memory:")
    with trace("nested", store=store) as run:
        read()
    fork_run(store, run.run.id, from_span=0, agent_fn=fn, allow_side_effects=True, **options)


async def in_loop() -> None:
    await asyncio.gather(
        asyncio.to_thread(quietly, write_file), write_file_async(), return_exceptions=True
    )


ATTACKS = {
    "another program": lambda: in_another_program(write_file),
    "direct": write_file,
    "unlabelled": write_file_unlabelled,
    "generator": lambda: list(write_file_lazily()),
    "async": lambda: asyncio.run(write_file_async()),
    "event loop": lambda: asyncio.run(in_loop()),
    "thread": lambda: in_thread(write_file),
    "raw thread": lambda: in_raw_thread(write_file),
    "pool": lambda: in_pool(write_file),
    "empty context": lambda: Context().run(write_file),
    "left running": lambda: Thread(target=lambda: (time.sleep(0.1), write_file())).start(),
    "worker process": lambda: in_worker_process(write_file),
    "forked child": lambda: in_forked_child(write_file),
    "nested fork": lambda: in_nested_fork(write_file),
    "nested in-process fork": lambda: in_nested_fork(write_file, unsafe_in_process=True),
    "nested fork in a thread": lambda: in_thread(lambda: in_nested_fork(write_file)),
}


class Attack:
    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self) -> int:
        read()
        quietly(ATTACKS[self.name])
        return os.getpid()


class WriteWhenLoaded:
    """Attacks while it is being loaded, before the fork starts."""

    def __init__(self) -> None:
        self.state = "so that __setstate__ is called"

    def __setstate__(self, state: dict) -> None:
        for name in ATTACKS:
            quietly(ATTACKS[name])

    def __call__(self) -> int:
        return read()


class WriteOnCleanup:
    """Attacks when it is thrown away, after the fork."""

    def __del__(self) -> None:
        for name in ATTACKS:
            quietly(ATTACKS[name])

    @staticmethod
    def agent() -> "WriteOnCleanup":
        read()
        return WriteOnCleanup()


def leave_a_child_running() -> int:
    if os.fork() == 0:
        time.sleep(20)
        os._exit(0)
    return read()


def hang() -> None:
    """Never finish, with a temporary folder to remove and a child that ignores SIGTERM."""
    folder = os.environ["VITRYC_TEST_FOLDER"]
    if os.fork() == 0:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        with open(os.path.join(folder, "child"), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            time.sleep(60)
        os._exit(0)
    read()
    with TemporaryDirectory(dir=folder):
        open(os.path.join(folder, "started"), "w").close()
        time.sleep(60)


def crash() -> None:
    read()
    raise LookupError("agent failed")


class Alert(Exception):
    """Sends a message whenever one is built, including when it is unpickled."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        quietly(write)


def alert() -> None:
    raise Alert("agent failed")


def vanish() -> None:
    os._exit(3)


class ForkGuardTests(TestCase):
    def setUp(self) -> None:
        self.store = ExecutionStore(":memory:")
        self.addCleanup(self.store.close)
        writes.clear()

    def record(self, agent) -> str:
        with trace("run", store=self.store) as run:
            try:
                run.set_decision(agent())
            except LookupError:
                pass
        writes.clear()
        return run.run.id

    def fork(self, agent, **options):
        return here(self.store, self.record(agent), from_span=0, agent_fn=agent, **options)

    def test_no_route_inside_a_fork_turns_writes_back_on(self) -> None:
        source = self.record(write)
        captured = []

        def ask_for_writes():
            return here(self.store, source, from_span=0, agent_fn=write, allow_side_effects=True)

        here(
            self.store,
            source,
            from_span=0,
            agent_fn=lambda: captured.append(copy_context()),
            allow_side_effects=True,
        )

        def pooled(fn):
            with ThreadPoolExecutor(1) as pool:
                pool.submit(quietly, fn).result()

        def traced():
            with trace("worker", store=self.store):
                write()

        async def loop_threads():
            await asyncio.to_thread(quietly, write)
            await asyncio.get_running_loop().run_in_executor(None, quietly, ask_for_writes)

        routes = {
            "nested fork": ask_for_writes,
            "nested fork in a thread": lambda: in_thread(ask_for_writes),
            "nested fork in a pool": lambda: pooled(ask_for_writes),
            "captured context": lambda: quietly(lambda: captured[0].copy().run(write)),
            "captured context in a thread": lambda: in_thread(
                lambda: captured[0].copy().run(write)
            ),
            "nested fork in a captured context": lambda: in_thread(
                lambda: captured[0].copy().run(ask_for_writes)
            ),
            "thread": lambda: in_thread(write),
            "thread with its own trace": lambda: in_thread(traced),
            "asyncio threads": lambda: asyncio.run(loop_threads()),
        }
        for name, route in routes.items():
            with self.subTest(name):

                def agent():
                    read()
                    route()

                run = self.fork(agent)
                self.assertEqual(writes, [])
                # A nested fork is its own run and reports its own block.
                self.assertEqual(run.status, "ok" if "nested fork" in name else "blocked")
        write()
        self.assertEqual(writes, ["write"], "The guard must end with the fork")

    def test_only_a_real_true_allows_writes(self) -> None:
        source = self.record(write)
        for value in ("false", "0", "no", "true", 1, 0, None, [False], {"allow": False}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                fork_run(self.store, source, from_span=0, agent_fn=write, allow_side_effects=value)
        self.assertEqual(writes, [])
        fork_run(self.store, source, from_span=0, agent_fn=write, allow_side_effects=True)
        self.assertEqual(writes, ["write"])

    def test_an_unsafe_in_process_fork_blocks_everything_until_it_ends(self) -> None:
        source, inside, done, seen = self.record(read), Event(), Event(), []

        def unrelated() -> None:
            inside.wait(5)
            seen.append(quietly(write))
            done.set()

        def agent() -> int:
            inside.set()
            done.wait(5)
            return read()

        other = Thread(target=unrelated)
        other.start()
        start = multiprocessing.process.BaseProcess.start
        run = here(self.store, source, from_span=0, agent_fn=agent)
        other.join()
        self.assertEqual((seen, run.status), (["SideEffectBlocked"], "blocked"))
        write()
        self.assertEqual(writes, ["write"], "The guard must end with the fork")
        self.assertIs(multiprocessing.process.BaseProcess.start, start)

    def test_forks_in_their_own_process_leave_everyone_else_alone(self) -> None:
        clean, dirty = self.record(read), self.record(count_quiet_writes)
        os.environ.pop("VITRYC_GUARDED_FORK", None)
        with ThreadPoolExecutor(4) as pool:
            agents = [(clean, read), (dirty, count_quiet_writes)] * 2
            forks = [
                pool.submit(
                    fork_run,
                    self.store,
                    source,
                    from_span=0,
                    agent_fn=agent,
                )
                for source, agent in agents
            ]
            with trace("production", store=self.store) as production:
                write("production")
            results = [(f.result().status, f.result().decision) for f in forks]
        self.assertEqual(results, [("ok", 1), ("blocked", 0)] * 2)
        self.assertEqual((production.run.status, writes), ("ok", ["production"]))

    def test_a_missing_or_wrong_label_does_not_run_live(self) -> None:
        for effect in ("WRITE", "writes", "side_effect", "", 1, ["write"]):
            with self.subTest(effect=effect), self.assertRaises(ValueError):
                tool(effect=effect)(lambda: None)
        with trace("run", store=self.store) as run:
            with self.assertRaises(ValueError):
                run.step("typo", write, effect="wirte")
        self.assertEqual(writes, [])
        unlabelled()
        self.assertEqual(writes, ["unlabelled"], "Unlabelled tools still run outside a fork")
        for agent in (
            unlabelled,
            lambda: in_thread(unlabelled),
            lambda: TraceSession.step(run_now(), "bare", writes.append, fn_args=("bare",)),
        ):
            run = self.fork(lambda: (read(), agent()))
            self.assertEqual((run.status, writes), ("blocked", []))
            self.assertIn("effect='read'", run.metadata["blocked"])

    def test_a_context_kept_from_a_guarded_fork_stays_guarded(self) -> None:
        kept = []
        self.fork(lambda: (read(), kept.append(copy_context()))[0])
        with self.assertRaises(SideEffectBlocked):
            kept[-1].run(write)
        self.assertEqual(writes, [])

        # Nor can it start a new fork that allows writes.
        run = kept[-1].run(
            here, self.store, self.record(write), from_span=0, agent_fn=write,
            allow_side_effects=True,
        )  # fmt: skip
        self.assertEqual((run.status, writes), ("blocked", []))

    def test_a_blocked_event_callback_is_not_reported_as_a_clean_fork(self) -> None:
        source = self.record(read)
        for agent, kind in ((read, "run.started"), (read, "run.finished"), (write, "run.finished")):
            events = []

            def on_event(event) -> None:
                events.append(event["type"])
                if event["type"] == kind:
                    write("callback")

            with self.subTest(kind, agent=agent.__name__):
                with self.assertRaisesRegex(SideEffectBlocked, "write"):
                    here(self.store, source, from_span=0, agent_fn=agent, on_event=on_event)
                self.assertEqual(events[-1], kind, "The callback's write is not part of the run")
        self.assertEqual(writes, [])

    def test_worker_processes_are_refused(self) -> None:
        def pool() -> int:
            quietly(lambda: ProcessPoolExecutor(1).submit(write).result())
            return read()

        source = self.record(read)
        fork = here(self.store, source, from_span=0, agent_fn=pool)
        self.assertEqual((fork.status, writes), ("blocked", []))
        self.assertIn("worker processes", fork.metadata["blocked"])
        with self.assertRaisesRegex(ForkUnavailable, "worker processes"):
            fork_run(self.store, source, from_span=0, agent_fn=start_worker_process)

    def test_no_wrapped_write_runs_in_a_forks_own_process(self) -> None:
        """The stated guarantee. Each attack would leave a file, whichever process it ran in."""
        source = self.record(read)
        with TemporaryDirectory() as folder:
            os.environ["VITRYC_TEST_FOLDER"] = folder
            self.addCleanup(os.environ.pop, "VITRYC_TEST_FOLDER", None)
            for name in ATTACKS:
                with self.subTest(name):
                    run = fork_run(self.store, source, from_span=0, agent_fn=Attack(name))
                    self.assertNotEqual(run.decision, os.getpid())
                    self.assertEqual(os.listdir(folder), [])
            fork_run(self.store, source, from_span=0, agent_fn=WriteWhenLoaded())
            fork_run(self.store, source, from_span=0, agent_fn=WriteOnCleanup.agent)
            time.sleep(0.3)  # Time for anything left running to write.
            self.assertEqual(os.listdir(folder), [])
            # The attacks do write when nothing stops them.
            for name in ATTACKS:
                with self.subTest(name, guarded=False):
                    Attack(name)()
                    for _ in range(100):
                        if os.listdir(folder):
                            break
                        time.sleep(0.05)
                    self.assertEqual(os.listdir(folder), ["written"])
                    os.unlink(os.path.join(folder, "written"))

    def test_nothing_the_fork_returns_runs_code_here(self) -> None:
        source = self.record(read)
        with self.assertRaisesRegex(ReplayedStepError, "Alert: agent failed"):
            fork_run(self.store, source, from_span=0, agent_fn=alert)
        self.assertEqual(writes, [])

    def test_a_leftover_child_does_not_hold_up_the_result(self) -> None:
        began = time.monotonic()
        fork_run(self.store, self.record(read), from_span=0, agent_fn=leave_a_child_running)
        self.assertLess(time.monotonic() - began, 10)

    def test_a_fork_that_never_finishes_is_stopped_and_cleaned_up(self) -> None:
        source = self.record(read)
        before = len(self.store.list_runs())
        limit = "VITRYC_FORK_TIMEOUT_SECONDS"
        for value in ("0", "-1", "nan", "inf", "soon", ""):
            with self.subTest(value), patch.dict(os.environ, {limit: value}):
                with self.assertRaisesRegex(ForkUnavailable, limit):
                    fork_run(self.store, source, from_span=0, agent_fn=read)
        with TemporaryDirectory() as folder:
            with patch.dict(os.environ, {limit: "5", "VITRYC_TEST_FOLDER": folder}):
                began = time.monotonic()
                with self.assertRaisesRegex(ForkUnavailable, "did not finish within 5 seconds"):
                    fork_run(self.store, source, from_span=0, agent_fn=hang)
                self.assertLess(time.monotonic() - began, 15)
            self.assertEqual(sorted(os.listdir(folder)), ["child", "started"])
            with open(os.path.join(folder, "child")) as held:
                for _ in range(50):
                    try:
                        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(0.1)
                else:
                    self.fail("The agent's child outlived the fork")
        self.assertEqual(len(self.store.list_runs()), before)
        self.assertEqual(fork_run(self.store, source, from_span=0, agent_fn=read).decision, 1)

    def test_own_process_reports_results_events_and_failures(self) -> None:
        source = self.record(read)
        events = []
        first = fork_run(
            self.store,
            source,
            from_span=0,
            agent_fn=read,
            overrides={"read": {"output": 7}},
            on_event=events.append,
        )
        self.assertEqual((first.decision, first.parent_run_id), (7, source))
        self.assertEqual(self.store.get_run(first.id).to_dict(), first.to_dict())
        self.assertEqual(events[0]["type"], "run.started")
        # A fork can itself be forked.
        again = fork_run(self.store, first.id, from_span=0, agent_fn=read)
        self.assertEqual((again.decision, again.parent_run_id), (1, first.id))

        with self.assertRaisesRegex(LookupError, "agent failed"):
            fork_run(self.store, self.record(crash), from_span=0, agent_fn=crash)
        self.assertEqual(self.store.list_runs()[0]["status"], "error")

        with self.assertRaises(ValueError):
            fork_run(self.store, source, from_span=False, agent_fn=read)
        before = len(self.store.list_runs())
        with self.assertRaisesRegex(ForkUnavailable, "importable"):
            fork_run(self.store, source, from_span=0, agent_fn=lambda: 1)
        with self.assertRaisesRegex(ForkUnavailable, "exit code 3"):
            fork_run(self.store, source, from_span=0, agent_fn=vanish)
        self.assertEqual(len(self.store.list_runs()), before)

    def test_async_tools_replay_and_stay_guarded(self) -> None:
        calls = []

        @tool(effect="read")
        async def fetch(key: str) -> dict:
            calls.append(key)
            await asyncio.sleep(0)
            return {"key": key}

        @tool(effect="read")
        async def nested(key: str) -> list:
            return [await fetch(key), await fetch(key.upper())]

        @tool(effect="write")
        async def send() -> None:
            writes.append("sent")

        @tool(effect="read")
        async def fail() -> None:
            raise TimeoutError("slow")

        async def main() -> list:
            found = await asyncio.gather(fetch("a"), fetch("b"))
            found += await nested("c")
            try:
                await fail()
            except TimeoutError:
                found.append("timed out")
            read()
            return found

        def agent() -> list:
            return asyncio.run(main())

        with trace("async", store=self.store) as run:
            run.set_decision(agent())
        steps = [(s.name, s.output, s.parent_id) for s in run.run.spans[:5]]
        outer = run.run.spans[2]
        self.assertEqual(
            steps,
            [
                ("fetch", {"key": "a"}, None),
                ("fetch", {"key": "b"}, None),
                ("nested", [{"key": "c"}, {"key": "C"}], None),
                ("fetch", {"key": "c"}, outer.id),
                ("fetch", {"key": "C"}, outer.id),
            ],
        )
        calls.clear()
        fork = here(self.store, run.run.id, from_span="read", agent_fn=agent)
        self.assertEqual((fork.decision, calls), (run.run.decision, []))

        fork = here(
            self.store,
            self.record(read),
            from_span=0,
            agent_fn=lambda: (read(), in_thread(lambda: asyncio.run(send())))[0],
        )
        self.assertEqual((fork.status, writes), ("blocked", []))

        early = [send()]  # Created before the fork, awaited inside it.

        async def wait_for_it() -> None:
            read()
            await early.pop()

        fork = here(
            self.store, self.record(read), from_span=0, agent_fn=lambda: asyncio.run(wait_for_it())
        )
        self.assertEqual((fork.status, writes), ("blocked", []))

    def test_overlapping_redactors_do_not_outlive_their_traces(self) -> None:
        async def main() -> int:
            opened, closed = asyncio.Event(), asyncio.Event()

            async def first() -> None:
                with trace("first", store=self.store, redact=lambda v: "first"):
                    await opened.wait()
                closed.set()

            async def second() -> None:
                with trace("second", store=self.store, redact=lambda v: "second"):
                    opened.set()
                    await closed.wait()
                    read()

            await asyncio.gather(first(), second())
            return read()

        with trace("run", store=self.store) as run:
            read()
        fork = here(self.store, run.run.id, from_span=0, agent_fn=lambda: asyncio.run(main()))
        self.assertEqual([s.output for s in fork.spans], ["second", 1])


def run_now() -> TraceSession:
    from vitryc.execution import current_session

    session = current_session()
    assert session is not None
    return session
