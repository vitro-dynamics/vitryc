"""A guarded fork must not write, and must not disturb anything else in the process.

Each case tries to get a write past the guard. Writes only append to a list. A fork in its
own process has its own copy of that list, so its agents return the count instead.
"""

import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextvars import copy_context
import multiprocessing
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from unittest import TestCase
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


def write_in_worker_process() -> str:
    read()
    os.environ.pop("VITRYC_GUARDED_FORK", None)
    context = multiprocessing.get_context("spawn")
    return quietly(lambda: ProcessPoolExecutor(1, mp_context=context).submit(write).result())


class Cleanup:
    """Tries to write from a worker process when it is thrown away, after the fork."""

    def __init__(self, folder: str) -> None:
        self.folder = folder

    def __del__(self) -> None:
        os.environ.pop("VITRYC_GUARDED_FORK", None)
        context = multiprocessing.get_context("spawn")
        worker = context.Process(target=write_file, args=(self.folder,))
        quietly(lambda: (worker.start(), worker.join()))


@tool(effect="write")
def write_file(folder: str) -> None:
    open(os.path.join(folder, "written"), "w").close()


class WriteWhenLoaded:
    """An agent that tries the same while it is being loaded, before the fork starts."""

    def __init__(self, folder: str) -> None:
        self.folder = folder

    def __setstate__(self, state: dict) -> None:
        Cleanup(state["folder"]).__del__()

    def __call__(self) -> int:
        return read()


def write_during_cleanup() -> Cleanup:
    read()
    return Cleanup(os.environ["VITRYC_TEST_FOLDER"])


def start_worker_process() -> None:
    read()
    multiprocessing.get_context("spawn").Process(target=print).start()


def write_in_another_program() -> int:
    code = "from vitryc import tool; tool(effect='write')(print)('wrote')"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, sys.path))}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True)
    return done.stdout.count(b"wrote")


def leave_a_child_running() -> int:
    if os.fork() == 0:
        time.sleep(20)
        os._exit(0)
    return read()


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
        return fork_run(self.store, self.record(agent), from_span=0, agent_fn=agent, **options)

    def test_no_route_inside_a_fork_turns_writes_back_on(self) -> None:
        source = self.record(write)
        captured = []

        def ask_for_writes():
            return fork_run(
                self.store, source, from_span=0, agent_fn=write, allow_side_effects=True
            )

        fork_run(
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
                fork_run(
                    self.store, source, from_span=0, agent_fn=write, allow_side_effects=value
                )
        self.assertEqual(writes, [])
        fork_run(self.store, source, from_span=0, agent_fn=write, allow_side_effects=True)
        self.assertEqual(writes, ["write"])

    def test_a_fork_is_refused_rather_than_block_other_work(self) -> None:
        source, stop = self.record(write), Event()
        other = Thread(target=stop.wait, name="web-server")
        other.start()
        try:
            with self.assertRaisesRegex(ForkUnavailable, "web-server"):
                fork_run(self.store, source, from_span=0, agent_fn=write)
            write()
            self.assertEqual(writes, ["write"], "A refused fork must not leave a guard behind")
            # Accepting the consequences: every write here is blocked, but only until it ends.
            shared = fork_run(
                self.store, source, from_span=0, agent_fn=write, isolation="shared"
            )
            self.assertEqual((shared.status, writes), ("blocked", ["write"]))
        finally:
            stop.set()
            other.join()
        self.assertEqual(self.fork(read).status, "ok")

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
                    isolation="process",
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

    def test_threads_that_outlive_the_fork_stay_blocked(self) -> None:
        source, go, results = self.record(write), Event(), []

        def late() -> None:
            go.wait(5)
            results.append(quietly(write))
            results.append(
                quietly(
                    lambda: fork_run(
                        self.store,
                        source,
                        from_span=0,
                        agent_fn=write,
                        allow_side_effects=True,
                        isolation="shared",
                    )
                )
            )

        workers = []

        def agent() -> int:
            workers.append(Thread(target=late))
            workers[-1].start()
            return read()

        go.set()
        recorded = self.record(agent)
        workers.pop().join()
        go.clear()
        results.clear()
        writes.clear()
        self.assertEqual(
            fork_run(self.store, recorded, from_span=0, agent_fn=agent).status, "ok"
        )
        write("ours")
        go.set()
        workers.pop().join()
        self.assertEqual(results[0], "SideEffectBlocked")
        self.assertEqual(writes, ["ours"])

    def test_a_context_kept_from_a_guarded_fork_stays_guarded(self) -> None:
        kept = []
        self.fork(lambda: (read(), kept.append(copy_context()))[0])
        with self.assertRaises(SideEffectBlocked):
            kept[-1].run(write)
        self.assertEqual(writes, [])

        # Nor can it start a new fork that allows writes.
        run = kept[-1].run(
            fork_run, self.store, self.record(write), from_span=0, agent_fn=write,
            allow_side_effects=True,
        )  # fmt: skip
        self.assertEqual((run.status, writes), ("blocked", []))

    def test_raw_threads_are_noticed(self) -> None:
        source, go, finished = self.record(read), Event(), Event()
        _thread.start_new_thread(lambda: (go.wait(5), finished.set()), ())
        time.sleep(0.05)
        with self.assertRaisesRegex(ForkUnavailable, "thread"):
            fork_run(self.store, source, from_span=0, agent_fn=read)
        go.set()
        finished.wait(5)
        time.sleep(0.05)

    def test_a_fork_beside_a_shared_one_is_still_refused(self) -> None:
        source, refused = self.record(read), []

        def beside() -> None:
            refused.append(
                quietly(lambda: fork_run(self.store, source, from_span=0, agent_fn=read))
            )

        def agent() -> int:  # The thread stands in for unrelated work in the same process.
            worker = Thread(target=beside)
            worker.start()
            worker.join()
            return fork_run(self.store, source, from_span=0, agent_fn=read).decision

        run = fork_run(self.store, source, from_span=0, agent_fn=agent, isolation="shared")
        self.assertEqual((refused, run.decision), (["ForkUnavailable"], 1))

    def test_the_guard_ends_with_the_outer_fork(self) -> None:
        source, started, go = self.record(read), Event(), Event()
        inner_results, workers = [], []

        def inner() -> int:
            started.set()
            go.wait(5)
            inner_results.append(quietly(write))
            return read()

        def agent() -> int:
            workers.append(
                Thread(
                    target=fork_run,
                    args=(self.store, source),
                    kwargs=dict(from_span=0, agent_fn=inner),
                )
            )
            workers[0].start()
            started.wait(5)
            return read()

        start = multiprocessing.process.BaseProcess.start
        fork_run(self.store, source, from_span=0, agent_fn=agent)
        write("ours")
        self.assertIs(multiprocessing.process.BaseProcess.start, start)
        proceed = Event()
        unrelated = Thread(target=lambda: (proceed.wait(5), write("unrelated")))
        unrelated.start()
        go.set()
        workers[0].join()
        proceed.set()
        unrelated.join()
        self.assertEqual(inner_results, ["SideEffectBlocked"])
        self.assertEqual(writes, ["ours", "unrelated"])

    def test_a_shared_fork_does_not_keep_blocking_unrelated_threads(self) -> None:
        source, go, workers = self.record(read), Event(), []

        def agent() -> int:  # Stands in for a server starting a thread at the same time.
            workers.append(Thread(target=lambda: (go.wait(5), write("later"))))
            workers[0].start()
            return read()

        fork_run(self.store, source, from_span=0, agent_fn=agent, isolation="shared")
        go.set()
        workers[0].join()
        self.assertEqual(writes, ["later"])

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
                    fork_run(self.store, source, from_span=0, agent_fn=agent, on_event=on_event)
                self.assertEqual(events[-1], kind, "The callback's write is not part of the run")
        self.assertEqual(writes, [])

    def test_worker_processes_are_refused(self) -> None:
        def pool() -> int:
            quietly(lambda: ProcessPoolExecutor(1).submit(write).result())
            return read()

        start = multiprocessing.process.BaseProcess.start
        with trace("run", store=self.store) as run:
            read()
        fork = fork_run(self.store, run.run.id, from_span=0, agent_fn=pool)
        self.assertEqual((fork.status, writes), ("blocked", []))
        self.assertIn("worker processes", fork.metadata["blocked"])
        self.assertIs(multiprocessing.process.BaseProcess.start, start)

        fork = fork_run(
            self.store,
            run.run.id,
            from_span=0,
            agent_fn=write_in_worker_process,
            isolation="process",
        )
        self.assertEqual((fork.status, fork.decision), ("blocked", "ForkUnavailable"))

        with self.assertRaisesRegex(ForkUnavailable, "worker processes"):
            fork_run(
                self.store,
                run.run.id,
                from_span=0,
                agent_fn=start_worker_process,
                isolation="process",
            )
        with TemporaryDirectory() as folder:
            os.environ["VITRYC_TEST_FOLDER"] = folder
            self.addCleanup(os.environ.pop, "VITRYC_TEST_FOLDER", None)
            for agent in (write_during_cleanup, WriteWhenLoaded(folder)):
                fork_run(
                    self.store, run.run.id, from_span=0, agent_fn=agent, isolation="process"
                )
                self.assertEqual(os.listdir(folder), [])

        # One that already existed could be working for the fork, so that is refused too.
        worker = multiprocessing.get_context("spawn").Process(target=time.sleep, args=(20,))
        worker.start()
        try:
            with self.assertRaisesRegex(ForkUnavailable, worker.name):
                fork_run(self.store, run.run.id, from_span=0, agent_fn=read)
        finally:
            worker.terminate()
            worker.join()

    def test_nothing_the_fork_returns_runs_code_here(self) -> None:
        source = self.record(read)
        with self.assertRaisesRegex(ReplayedStepError, "Alert: agent failed"):
            fork_run(self.store, source, from_span=0, agent_fn=alert, isolation="process")
        self.assertEqual(writes, [])

    def test_other_programs_and_forked_children_of_a_forks_own_process(self) -> None:
        source = self.record(read)
        other = fork_run(
            self.store,
            source,
            from_span=0,
            agent_fn=write_in_another_program,
            isolation="process",
        )
        self.assertEqual(other.decision, 0)
        began = time.monotonic()
        fork_run(
            self.store, source, from_span=0, agent_fn=leave_a_child_running, isolation="process"
        )
        self.assertLess(time.monotonic() - began, 10, "The fork waited for a leftover child")

    def test_own_process_reports_results_events_and_failures(self) -> None:
        source = self.record(read)
        events = []
        first = fork_run(
            self.store,
            source,
            from_span=0,
            agent_fn=read,
            overrides={"read": {"output": 7}},
            isolation="process",
            on_event=events.append,
        )
        self.assertEqual((first.decision, first.parent_run_id), (7, source))
        self.assertEqual(self.store.get_run(first.id).to_dict(), first.to_dict())
        self.assertEqual(events[0]["type"], "run.started")
        # A fork can itself be forked.
        again = fork_run(self.store, first.id, from_span=0, agent_fn=read, isolation="process")
        self.assertEqual((again.decision, again.parent_run_id), (1, first.id))

        with self.assertRaisesRegex(LookupError, "agent failed"):
            fork_run(
                self.store, self.record(crash), from_span=0, agent_fn=crash, isolation="process"
            )
        self.assertEqual(self.store.list_runs()[0]["status"], "error")

        with self.assertRaises(ValueError):
            fork_run(self.store, source, from_span=False, agent_fn=read)
        before = len(self.store.list_runs())
        with self.assertRaisesRegex(ForkUnavailable, "imported"):
            fork_run(self.store, source, from_span=0, agent_fn=lambda: 1, isolation="process")
        with self.assertRaisesRegex(ForkUnavailable, "exit code 3"):
            fork_run(self.store, source, from_span=0, agent_fn=vanish, isolation="process")
        with self.assertRaises(ValueError):
            fork_run(
                self.store,
                source,
                from_span=0,
                agent_fn=read,
                isolation="process",
                allow_side_effects=True,
            )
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
        fork = fork_run(self.store, run.run.id, from_span="read", agent_fn=agent)
        self.assertEqual((fork.decision, calls), (run.run.decision, []))

        fork = fork_run(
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

        fork = fork_run(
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
        fork = fork_run(
            self.store, run.run.id, from_span=0, agent_fn=lambda: asyncio.run(main())
        )
        self.assertEqual([s.output for s in fork.spans], ["second", 1])


def run_now() -> TraceSession:
    from vitryc.execution import current_session

    session = current_session()
    assert session is not None
    return session
