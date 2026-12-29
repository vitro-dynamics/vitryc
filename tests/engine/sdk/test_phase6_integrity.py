"""Phase 6 Execution Integrity regression & acceptance tests.

Directly reproduces and verifies fixes for every finding in the independent
f374cbc engineering review:
1. P0: Nested `trace()` inside `fork_run()` never drops replay/write guards.
2. Repeated tool names: selecting occurrence #2 never modifies occurrence #1.
3. Nested parent/child spans receive unique monotonic `seq` values in SQLite.
4. Mutable inputs/outputs are deep-snapshotted; replays stay immutable.
5. Provider instrumentation preserves native SDK objects & propagates `context` overrides.
6. End-to-end acceptance loop: capture -> unmodified replay (0 writes, identical) ->
   single-step override -> recompute downstream -> independently verified outcome.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from vitryc.execution import (
    ExecutionStore,
    ReplayedStepError,
    SideEffectBlocked,
    current_session,
    fork_run,
    tool,
    trace,
)
from vitryc.integrations.providers import instrument_anthropic, instrument_openai


class _NativeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _NativeChoice:
    def __init__(self, content: str) -> None:
        self.message = _NativeMessage(content)


class _NativeUsage:
    def __init__(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens


class _NativeChatCompletion:
    """Mimics an OpenAI Pydantic SDK response (attribute access, NOT a dict)."""

    def __init__(self, content: str, model: str, prompt_tokens: int = 100) -> None:
        self.model = model
        self.choices = [_NativeChoice(content)]
        self.usage = _NativeUsage(prompt_tokens, 12)

    def model_dump(self) -> dict:
        return {
            "model": self.model,
            "choices": [{"message": {"content": self.choices[0].message.content}}],
            "usage": {
                "prompt_tokens": self.usage.prompt_tokens,
                "completion_tokens": self.usage.completion_tokens,
            },
        }


class Phase6ExecutionIntegrityTests(TestCase):
    def test_p0_nested_trace_cannot_escape_fork_replay_or_repeat_writes(self) -> None:
        store = ExecutionStore(":memory:")
        writes = 0

        @tool(kind="tool", effect="read")
        def read_state() -> dict:
            return {"amount": 4200}

        @tool(kind="tool", effect="write")
        def charge_card(amount: int) -> dict:
            nonlocal writes
            writes += 1
            return {"charged": amount}

        def agent_with_own_trace() -> dict:
            # Real agents commonly create their own `with vitryc.trace(...)` block!
            with trace("inner-agent", store=store) as s:
                st = read_state()
                res = charge_card(st["amount"])
                s.set_decision(res)
                return res

        # Original run executes 1 write
        orig_res = agent_with_own_trace()
        self.assertEqual(orig_res, {"charged": 4200})
        self.assertEqual(writes, 1)
        orig_id = store.list_runs()[0]["id"]

        # Forking MUST inherit replay guardrails across the nested `with trace(...)`
        forked = fork_run(
            store,
            orig_id,
            from_span="charge_card",
            agent_fn=agent_with_own_trace,
        unsafe_in_process=True,
        )
        self.assertEqual(writes, 1, "Write tool must NOT execute again during forked replay")
        self.assertEqual(forked.status, "blocked")
        self.assertEqual(forked.mode, "reexecution")
        self.assertEqual(len(forked.spans), 2)
        self.assertEqual(forked.spans[0].status, "replayed")
        self.assertEqual(forked.spans[1].status, "blocked")

    def test_nested_parent_child_spans_keep_unique_seq_in_sqlite(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "nested.sqlite3"
            store = ExecutionStore(db)

            @tool(kind="tool", effect="read")
            def child_lookup(k: str) -> dict:
                return {"key": k, "val": 99}

            @tool(kind="agent", effect="read")
            def parent_step() -> dict:
                c = child_lookup("x")
                return {"wrapped": c["val"]}

            with trace("nested-run", store=store) as session:
                out = parent_step()
                session.set_decision(out)

            reopened = ExecutionStore(db)
            loaded = reopened.get_run(session.run.id)
            assert loaded is not None
            self.assertEqual(len(loaded.spans), 2)
            self.assertEqual([s.seq for s in loaded.spans], [0, 1])
            self.assertEqual([s.name for s in loaded.spans], ["parent_step", "child_lookup"])
            self.assertEqual(loaded.spans[1].parent_id, loaded.spans[0].id)

    def test_repeated_tool_names_override_only_targeted_occurrence(self) -> None:
        store = ExecutionStore(":memory:")
        calls: list[str] = []

        @tool(kind="tool", effect="read")
        def db_lookup(key: str) -> dict:
            calls.append(key)
            return {"key": key, "value": f"orig-{key}"}

        def agent() -> list[str]:
            a = db_lookup("first")
            b = db_lookup("second")
            return [a["value"], b["value"]]

        with trace("repeated-tools", store=store) as orig:
            orig.set_decision(agent())
        self.assertEqual(orig.run.decision, ["orig-first", "orig-second"])
        second_span = orig.run.spans[1]

        # Target ONLY the 2nd occurrence by exact span ID; 1st must replay untouched!
        forked = fork_run(
            store,
            orig.run.id,
            from_span=second_span.id,
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={second_span.id: {"output": {"key": "second", "value": "edited-second"}}},
        )
        self.assertEqual(calls, ["first", "second"], "1st call replayed; 2nd overridden")
        self.assertEqual(forked.spans[0].status, "replayed")
        self.assertEqual(forked.spans[0].output, {"key": "first", "value": "orig-first"})
        self.assertTrue(forked.spans[1].overridden)
        self.assertEqual(forked.decision, ["orig-first", "edited-second"])

    def test_mutable_captured_data_cannot_corrupt_cassette_or_replay(self) -> None:
        store = ExecutionStore(":memory:")

        @tool(kind="tool", effect="read")
        def fetch_items() -> dict:
            return {"items": ["a"]}

        def agent() -> list[str]:
            data = fetch_items()
            # Mutate the returned dict/list in place!
            data["items"].append("mutated-in-agent")
            return list(data["items"])

        with trace("mutating-agent", store=store) as orig:
            orig.set_decision(agent())

        saved = store.get_run(orig.run.id)
        assert saved is not None
        # Stored span output must reflect the original value BEFORE in-place mutation
        self.assertEqual(saved.spans[0].output, {"items": ["a"]})

        # Unmodified replay produces the EXACT same result (not ["a", "mutated", "mutated"])
        replayed = fork_run(store, orig.run.id, from_span=0, agent_fn=agent, unsafe_in_process=True, overrides={})
        self.assertEqual(replayed.decision, ["a", "mutated-in-agent"])

    def test_provider_preserves_native_sdk_objects_and_propagates_context_overrides(self) -> None:
        store = ExecutionStore(":memory:")
        received_messages: list[list[dict]] = []

        class _NativeOpenAI:
            def __init__(self) -> None:
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, *, model: str, messages: list[dict], **kwargs) -> _NativeChatCompletion:
                received_messages.append(messages)
                text = " ".join(m["content"] for m in messages)
                return _NativeChatCompletion(
                    content="approved" if "NEW_CONTEXT" in text else "rejected",
                    model=model,
                    prompt_tokens=200 if "NEW_CONTEXT" in text else 300,
                )

        client = instrument_openai(_NativeOpenAI())

        def agent() -> str:
            resp = client.chat.completions.create(
                model="gpt-4.1",
                messages=[{"role": "user", "content": "OLD_CONTEXT"}],
            )
            # Must work with native attribute access, NOT dict indexing!
            self.assertIsInstance(resp, _NativeChatCompletion)
            return resp.choices[0].message.content

        with trace("native-openai", store=store) as orig:
            orig.set_decision(agent())
        self.assertEqual(orig.run.decision, "rejected")
        self.assertEqual(received_messages[0][0]["content"], "OLD_CONTEXT")

        # Overriding `context` MUST actually pass the new `messages` to the provider!
        forked = fork_run(
            store,
            orig.run.id,
            from_span=0,
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={
                0: {"context": [{"role": "user", "content": "NEW_CONTEXT"}]}
            },
        )
        self.assertEqual(received_messages[1][0]["content"], "NEW_CONTEXT")
        self.assertEqual(forked.decision, "approved")
        self.assertEqual(forked.spans[0].context, [{"role": "user", "content": "NEW_CONTEXT"}])

        # Also check Anthropic context propagation
        anth_received: list[list[dict]] = []

        class _NativeAnthropic:
            def __init__(self) -> None:
                self.messages = SimpleNamespace(create=self._create)

            def _create(self, *, model: str, messages: list[dict], **kwargs):
                anth_received.append(messages)
                return SimpleNamespace(
                    content=[SimpleNamespace(text=messages[0]["content"])],
                    usage=SimpleNamespace(input_tokens=50, output_tokens=5),
                )

        aclient = instrument_anthropic(_NativeAnthropic())

        def anth_agent() -> str:
            r = aclient.messages.create(
                model="claude-sonnet-4-6",
                messages=[{"role": "user", "content": "orig"}],
            )
            return r.content[0].text

        with trace("native-anthropic", store=store) as a_orig:
            a_orig.set_decision(anth_agent())
        a_fork = fork_run(
            store,
            a_orig.run.id,
            from_span=0,
            agent_fn=anth_agent,
            unsafe_in_process=True,
            overrides={0: {"context": [{"role": "user", "content": "patched"}]}},
        )
        self.assertEqual(anth_received[1][0]["content"], "patched")
        self.assertEqual(a_fork.decision, "patched")

    def test_guard_holds_in_worker_threads_and_nested_forks(self) -> None:
        store = ExecutionStore(":memory:")
        writes: list[int] = []

        @tool(effect="read")
        def read() -> int:
            return 1

        @tool(effect="write")
        def write() -> int:
            writes.append(1)
            return 1

        with trace("inner", store=store) as inner:
            write()

        def threaded() -> int:
            with ThreadPoolExecutor(1) as pool:
                try:
                    pool.submit(write).result()
                except SideEffectBlocked:
                    pass  # Even an agent that hides the block cannot make the fork look clean.
            return read()

        def threaded_traced() -> int:
            def worker() -> None:
                with trace("worker-thread", store=store):
                    write()

            with ThreadPoolExecutor(1) as pool:
                try:
                    pool.submit(worker).result()
                except SideEffectBlocked:
                    pass
            return read()

        def nested() -> int:
            fork_run(store, inner.run.id, from_span=0, agent_fn=write, allow_side_effects=True, unsafe_in_process=True)
            return read()

        for agent, status in ((threaded, "blocked"), (threaded_traced, "blocked"), (nested, "ok")):
            with trace("outer", store=store) as orig:
                agent()
            writes.clear()
            forked = fork_run(store, orig.run.id, from_span="read", agent_fn=agent, unsafe_in_process=True)
            self.assertEqual(writes, [], agent.__name__)
            self.assertEqual(forked.status, status)
        write()
        self.assertEqual(writes, [1], "The guard must end with the fork")
        import vitryc
        self.assertIs(vitryc.ReplayedStepError, ReplayedStepError)

    def test_failed_save_releases_the_guarded_session(self) -> None:
        store = ExecutionStore(":memory:")

        @tool(effect="read")
        def read() -> int:
            return 1

        with trace("run", store=store) as orig:
            read()
        with patch.object(store, "save_run", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                fork_run(store, orig.run.id, from_span=0, agent_fn=read, unsafe_in_process=True)
        self.assertIsNone(current_session())
        # Mixed integer and string keys used to be what broke the save.
        mixed = {0: {"output": 2}, "read#1": {"output": 3}}
        self.assertEqual(fork_run(store, orig.run.id, from_span=0, agent_fn=read, unsafe_in_process=True, overrides=mixed).decision, 2)

    def test_upstream_errors_replay_as_errors(self) -> None:
        class ProviderDown(Exception):
            pass

        for error, expected in ((TimeoutError, TimeoutError), (ProviderDown, ReplayedStepError)):
            store = ExecutionStore(":memory:")

            @tool(effect="read")
            def call_provider(error=error) -> None:
                raise error("down")

            @tool(effect="read")
            def after() -> int:
                return 1

            seen: list[type] = []

            def agent() -> int:
                try:
                    call_provider()
                except Exception as exc:
                    seen.append(type(exc))
                return after()

            with trace("fails", store=store) as orig:
                agent()
            forked = fork_run(store, orig.run.id, from_span="after", agent_fn=agent, unsafe_in_process=True)
            self.assertEqual(seen, [error, expected])
            self.assertEqual(forked.status, "error")

    def test_agents_own_redaction_applies_inside_a_fork(self) -> None:
        store = ExecutionStore(":memory:")

        @tool(effect="read")
        def secret() -> str:
            return "sk-live"

        def agent() -> None:
            with trace("private", store=store, redact=lambda value: "[hidden]"):
                secret()

        agent()
        forked = fork_run(store, store.list_runs()[0]["id"], from_span=0, agent_fn=agent, unsafe_in_process=True)
        self.assertEqual(forked.spans[0].output, "[hidden]")

    def test_neural_lab_modules_import_cleanly(self) -> None:
        import lab.neural.calibration
        import lab.neural.protocol
        import lab.neural.replay
        import lab.neural.server

        self.assertTrue(callable(lab.neural.server.serve))
        self.assertTrue(callable(lab.neural.protocol.validate))
        self.assertTrue(callable(lab.neural.replay.replay))
        self.assertTrue(callable(lab.neural.calibration.calibrate))
