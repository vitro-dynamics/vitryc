"""Tests for Google Gemini, open-weight providers, structured log sinks, and high-risk domains."""

from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.domains import run_all
from vitryc import (
    ExecutionStore,
    HttpLogSink,
    JsonlSink,
    MultiSink,
    fork_run,
    instrument_gemini,
    instrument_open_weights,
    trace,
)
from vitryc.sdk.localization import _comparison_output


@dataclass
class _FakeGeminiUsage:
    prompt_token_count: int
    candidates_token_count: int


@dataclass
class _FakeGeminiResponse:
    text: str
    response_id: str
    usage_metadata: _FakeGeminiUsage

    def model_dump(self) -> dict:
        return {
            "text": self.text,
            "response_id": self.response_id,
            "candidates": [{"content": {"parts": [{"text": self.text}]}}],
            "usage_metadata": {
                "prompt_token_count": self.usage_metadata.prompt_token_count,
                "candidates_token_count": self.usage_metadata.candidates_token_count,
            },
        }


class _FakeGeminiModels:
    def __init__(self) -> None:
        self.seen_contents: list[object] = []

    def generate_content(self, *, model: str, contents: object) -> _FakeGeminiResponse:
        self.seen_contents.append(contents)
        reply = "hold" if "build-99" in str(contents) else "ship"
        return _FakeGeminiResponse(
            text=reply,
            response_id=f"resp-{len(self.seen_contents)}",
            usage_metadata=_FakeGeminiUsage(prompt_token_count=120, candidates_token_count=12),
        )


class _FakeGeminiClient:
    def __init__(self) -> None:
        self.models = _FakeGeminiModels()


class _FakeOpenWeightsCompletions:
    def create(self, *, model: str, messages: list[dict]) -> dict:
        text = "hold" if "elevated" in json.dumps(messages) else "approve"
        return {
            "id": "cmpl-local-1",
            "object": "chat.completion",
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 88, "completion_tokens": 9},
        }


class _FakeOpenWeightsChat:
    def __init__(self) -> None:
        self.completions = _FakeOpenWeightsCompletions()


class _FakeOpenWeightsClient:
    def __init__(self) -> None:
        self.chat = _FakeOpenWeightsChat()


class ProviderSinkAndDomainTests(unittest.TestCase):
    def test_google_gemini_instrumentation_preserves_native_object_and_normalizes_usage(self) -> None:
        client = instrument_gemini(_FakeGeminiClient())
        store = ExecutionStore(":memory:")
        try:
            with trace("gemini-agent", store=store) as sess:
                resp = client.models.generate_content(
                    model="gemini-2.5-pro", contents="Check build-42"
                )
                # Native SDK object is preserved intact.
                self.assertIsInstance(resp, _FakeGeminiResponse)
                self.assertEqual(resp.text, "ship")
                sess.set_decision(resp.text)

            span = sess.run.spans[0]
            self.assertEqual(span.name, "google.models.generate_content")
            self.assertEqual(span.model, "gemini-2.5-pro")
            self.assertEqual(span.input_tokens, 120)
            self.assertEqual(span.output_tokens, 12)
            self.assertEqual(span.output["_provider"], "google")
            # Localization comparator strips volatile Google envelope metadata cleanly.
            normalized = _comparison_output(span)
            self.assertNotIn("response_id", normalized)
            self.assertNotIn("usage_metadata", normalized)
            self.assertEqual(normalized["text"], "ship")

            # Context override propagates directly into `contents`.
            def rerun() -> str:
                return client.models.generate_content(
                    model="gemini-2.5-pro", contents="Check build-42"
                ).text

            forked = fork_run(
                store,
                sess.run.id,
                from_span=span.id,
                agent_fn=rerun,
                overrides={span.id: {"context": "Check build-99"}},
                unsafe_in_process=True,
            )
            self.assertEqual(forked.spans[0].output["text"], "hold")
            self.assertEqual(client.models.seen_contents[-1], "Check build-99")
        finally:
            store.close()

    def test_open_weights_client_and_local_callable_instrumentation(self) -> None:
        ow_client = instrument_open_weights(_FakeOpenWeightsClient())

        def local_hf(*, messages: list[dict], model: str = "Qwen/Qwen2.5-7B-Instruct") -> dict:
            return {"text": "local-reply", "usage": {"input_tokens": 42, "output_tokens": 7}}

        wrapped_hf = instrument_open_weights(local_hf, model="Qwen/Qwen2.5-7B-Instruct")
        store = ExecutionStore(":memory:")
        try:
            with trace("open-weights-agent", store=store) as sess:
                r1 = ow_client.chat.completions.create(
                    model="llama-3.3-70b", messages=[{"role": "user", "content": "ok"}]
                )
                r2 = wrapped_hf(messages=[{"role": "user", "content": "check"}])
                self.assertEqual(r1["choices"][0]["message"]["content"], "approve")
                self.assertEqual(r2["text"], "local-reply")

            self.assertEqual(sess.run.spans[0].output["_provider"], "open_weights")
            self.assertEqual(sess.run.spans[0].input_tokens, 88)
            self.assertEqual(sess.run.spans[1].name, "open_weights.generate")
            self.assertEqual(sess.run.spans[1].model, "Qwen/Qwen2.5-7B-Instruct")
            self.assertEqual(sess.run.spans[1].input_tokens, 42)
        finally:
            store.close()

    def test_jsonl_http_and_multi_sinks(self) -> None:
        buf = StringIO()
        seen: list[dict] = []
        sink = MultiSink(JsonlSink(buf, service="vitryc-test"), seen.append)
        with self.assertRaises(ValueError):
            HttpLogSink("ftp://invalid.example/logs")

        store = ExecutionStore(":memory:")
        try:
            with trace("sink-run", store=store, on_event=sink) as sess:
                sess.step("ping", lambda: "pong", effect="read")
        finally:
            store.close()

        lines = [json.loads(line) for line in buf.getvalue().strip().splitlines()]
        self.assertGreaterEqual(len(lines), 2)
        self.assertEqual(lines[0]["schema"], "vitryc-event-v1")
        self.assertEqual(lines[0]["service"], "vitryc-test")
        self.assertEqual(len(seen), len(lines))

    def test_all_ten_high_risk_domain_playbooks_block_writes_and_verify_evidence(self) -> None:
        with TemporaryDirectory() as tmp:
            jsonl = Path(tmp) / "events.jsonl"
            results = run_all.run_all(jsonl_path=jsonl)
            self.assertEqual(len(results), 10)
            for item in results:
                self.assertEqual(item["original_support"], "contradicted", item)
                self.assertEqual(item["blocked_fork_status"], "blocked", item)
                self.assertEqual(item["corrected_support"], "supported", item)
                self.assertEqual(item["guarded_live_writes"], 0, item)
            events = [json.loads(line) for line in jsonl.read_text(encoding="utf-8").splitlines()]
            self.assertGreater(len(events), 20)
            self.assertTrue(all(e["schema"] == "vitryc-event-v1" for e in events))
