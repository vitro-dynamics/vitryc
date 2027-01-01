"""Tests for OpenAI, Anthropic, and LangChain/LangGraph full-payload instrumentation + Fork & Replay."""

from types import SimpleNamespace
from unittest import TestCase

from vitryc.execution import ExecutionStore, compare_runs, fork_run, tool, trace
from vitryc.integrations.providers import (
    MODEL_CATALOG,
    DevToolsLangChainRecorder,
    instrument,
    instrument_anthropic,
    instrument_openai,
)


class _FakeOpenAI:
    def __init__(self) -> None:
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat_create))
        self.responses = SimpleNamespace(create=self._responses_create)

    def _chat_create(self, *, model: str, messages: list[dict], **kwargs):
        self.calls += 1
        prompt = " ".join(m.get("content", "") for m in messages)
        decision = "approved" if "5000" in prompt or model == "gpt-4.1" else "rejected"
        return {
            "id": f"chatcmpl-{self.calls}",
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": decision}}],
            "usage": {"prompt_tokens": 2100 if decision == "approved" else 2600, "completion_tokens": 12},
        }

    def _responses_create(self, *, model: str, input: str, **kwargs):
        self.calls += 1
        return {
            "id": f"resp-{self.calls}",
            "model": model,
            "output_text": f"ok:{input}",
            "usage": {"input_tokens": 120, "output_tokens": 8},
        }


class _FakeAnthropic:
    def __init__(self) -> None:
        self.calls = 0
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, *, model: str, messages: list[dict], system: str = "", **kwargs):
        self.calls += 1
        allow = "allow_5000" in system
        return {
            "id": f"msg-{self.calls}",
            "model": model,
            "content": [{"type": "text", "text": "approved" if allow else "rejected"}],
            "usage": {"input_tokens": 1500, "output_tokens": 20},
        }


class ProviderInstrumentationTests(TestCase):
    def test_openai_instrumentation_and_model_swap_fork(self) -> None:
        store = ExecutionStore(":memory:")
        client = instrument_openai(_FakeOpenAI())
        db_hits = 0

        @tool(kind="tool", effect="read")
        def lookup_order(order_id: str) -> dict:
            nonlocal db_hits
            db_hits += 1
            return {"order_id": order_id, "cents": 4200}

        def agent() -> str:
            order = lookup_order("S17")
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": f"Order {order['order_id']} cents={order['cents']}"}],
            )
            return resp["choices"][0]["message"]["content"]

        with trace("openai-agent", store=store) as orig:
            orig.set_decision(agent())

        self.assertEqual(db_hits, 1)
        self.assertEqual(client.calls, 1)
        self.assertEqual(orig.run.decision, "rejected")
        self.assertEqual(orig.run.input_tokens, 2600)

        # Fork at the OpenAI call and swap the model to gpt-4.1; lookup_order is replayed!
        forked = fork_run(
            store,
            orig.run.id,
            from_span="openai.chat.completions",
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={"openai.chat.completions": {"model": "gpt-4.1"}},
        )
        self.assertEqual(db_hits, 1)
        self.assertEqual(client.calls, 2)
        self.assertEqual(forked.decision, "approved")
        self.assertEqual(forked.spans[0].status, "replayed")
        self.assertEqual(forked.spans[1].model, "gpt-4.1")

        diff = compare_runs(orig.run, forked)
        self.assertEqual(diff["summary"]["input_tokens"]["delta"], -500)
        self.assertEqual(diff["summary"]["decision"], {"original": "rejected", "experiment": "approved"})

    def test_anthropic_instrumentation_and_system_prompt_fork(self) -> None:
        store = ExecutionStore(":memory:")
        client = instrument_anthropic(_FakeAnthropic())

        def agent() -> str:
            resp = client.messages.create(
                model="claude-sonnet-4-6",
                system="limit_2000",
                messages=[{"role": "user", "content": "Refund $42"}],
            )
            return resp["content"][0]["text"]

        with trace("anthropic-agent", store=store) as orig:
            orig.set_decision(agent())
        self.assertEqual(orig.run.decision, "rejected")

        forked = fork_run(
            store,
            orig.run.id,
            from_span="anthropic.messages",
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={"anthropic.messages": {"kwargs": {"system": "allow_5000"}}},
        )
        self.assertEqual(forked.decision, "approved")
        self.assertEqual(forked.spans[0].overridden, True)

    def test_langchain_full_payload_recorder(self) -> None:
        store = ExecutionStore(":memory:")
        with trace("langgraph-run", store=store) as session:
            rec = DevToolsLangChainRecorder(session)
            rec.on_retriever_start({"name": "kb_retriever"}, "refund policy", run_id="r-1")
            rec.on_retriever_end([{"page_content": "Refunds <= $50 allowed"}], run_id="r-1")
            rec.on_tool_start({"name": "stripe_lookup"}, "S17", run_id="t-1")
            rec.on_tool_end({"status": "settled", "cents": 4200}, run_id="t-1")
            rec.on_chat_model_start(
                {"name": "ChatAnthropic"},
                [[{"role": "user", "content": "Verify S17"}]],
                run_id="m-1",
                invocation_params={"model": "claude-sonnet-4-6"},
            )
            rec.on_llm_end(
                {"text": "approved", "usage": {"input_tokens": 900, "output_tokens": 15}},
                run_id="m-1",
            )
            session.set_decision("approved")

        saved = store.get_run(session.run.id)
        assert saved is not None
        self.assertEqual([s.kind for s in saved.spans], ["retrieval", "tool", "model"])
        self.assertEqual(saved.spans[0].output["documents"][0]["page_content"], "Refunds <= $50 allowed")
        self.assertEqual(saved.input_tokens, 900)
        self.assertEqual(saved.output_tokens, 15)

    def test_unified_instrument_across_claude_openai_gemini_huggingface_qwen(self) -> None:
        store = ExecutionStore(":memory:")

        class _FakeGemini:
            def __init__(self) -> None:
                self.models = SimpleNamespace(generate_content=self._gen)

            def _gen(self, *, contents, model: str = "gemini-2.5-pro", **kwargs):
                return {"text": f"gem:{contents}", "usage_metadata": {"prompt_token_count": 40, "candidates_token_count": 6}}

        class _FakeHF:
            def chat_completion(self, *, messages, model: str | None = None, **kwargs):
                return {"choices": [{"message": {"content": "hf-ok"}}], "usage": {"prompt_tokens": 55, "completion_tokens": 9}}

        class _FakeQwen:
            def __init__(self) -> None:
                self.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, *, messages, model: str | None = None, **kwargs):
                return {"choices": [{"message": {"content": "qwen-ok"}}], "usage": {"prompt_tokens": 70, "completion_tokens": 11}}

        class _FakeXai:
            def __init__(self) -> None:
                self.base_url = "https://api.x.ai/v1"
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, *, messages, model: str | None = None, **kwargs):
                return {"choices": [{"message": {"content": "grok-ok"}}], "usage": {"prompt_tokens": 64, "completion_tokens": 10}}

        class _FakeDeepSeek:
            def __init__(self) -> None:
                self.base_url = "https://api.deepseek.com"
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            def _create(self, *, messages, model: str | None = None, **kwargs):
                return {"choices": [{"message": {"content": "ds-ok"}}], "usage": {"prompt_tokens": 50, "completion_tokens": 7}}

        claude = instrument(_FakeAnthropic(), provider="claude", model="claude-sonnet-4-6")
        openai = instrument(_FakeOpenAI(), provider="openai", model="gpt-5.4")
        gemini = instrument(_FakeGemini(), provider="gemini", model="gemini-2.5-pro")
        grok = instrument(_FakeXai(), provider="grok", model="grok-4")
        auto_xai = instrument(_FakeXai())
        deepseek = instrument(_FakeDeepSeek())
        hf = instrument(_FakeHF(), provider="huggingface", model="meta-llama/Llama-3.3-70B-Instruct")
        qwen = instrument(_FakeQwen(), provider="qwen", model="qwen3-32b")
        auto_qwen = instrument(_FakeQwen())

        with trace("multi-provider", store=store) as s:
            claude.messages.create(model="claude-sonnet-4-6", system="allow_5000", messages=[{"role": "user", "content": "hi"}])
            openai.chat.completions.create(model="gpt-5.4", messages=[{"role": "user", "content": "5000"}])
            gemini.models.generate_content(contents="check")
            grok.chat.completions.create(messages=[{"role": "user", "content": "hi"}])
            auto_xai.chat.completions.create(model="grok-3-mini", messages=[{"role": "user", "content": "auto"}])
            deepseek.chat.completions.create(model="deepseek-reasoner", messages=[{"role": "user", "content": "auto"}])
            hf.chat_completion(messages=[{"role": "user", "content": "hi"}])
            qwen.chat.completions.create(messages=[{"role": "user", "content": "hi"}])
            auto_qwen.chat.completions.create(model="qwen3-32b", messages=[{"role": "user", "content": "auto"}])

        saved = store.get_run(s.run.id)
        assert saved is not None
        self.assertEqual(
            [(sp.name, sp.model) for sp in saved.spans],
            [
                ("claude.messages", "claude-sonnet-4-6"),
                ("openai.chat.completions", "gpt-5.4"),
                ("gemini.models.generate_content", "gemini-2.5-pro"),
                ("grok.chat.completions", "grok-4"),
                ("xai.chat.completions", "grok-3-mini"),
                ("deepseek.chat.completions", "deepseek-reasoner"),
                ("huggingface.chat_completion", "meta-llama/Llama-3.3-70B-Instruct"),
                ("qwen.chat.completions", "qwen3-32b"),
                ("qwen.chat.completions", "qwen3-32b"),
            ],
        )
        self.assertIn("grok-4", MODEL_CATALOG["xai"])
        self.assertIn("deepseek-reasoner", MODEL_CATALOG["deepseek"])
        self.assertIn("qwen3-32b", MODEL_CATALOG["qwen"])
        with self.assertRaises(ValueError):
            instrument(_FakeOpenAI(), provider="unknown-vendor")  # type: ignore[arg-type]
