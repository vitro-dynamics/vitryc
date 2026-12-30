from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from examples.localize import investigate
from examples.release_agent import agent, baseline, build_summary, channel, advise
from vitryc.execution import ExecutionStore, current_session, tool, trace
from vitryc.integrations.providers import instrument_anthropic, instrument_openai
from vitryc.sdk.localization import _comparison_output, screen


def provider_agent():
    summary = build_summary()
    decision = "ship" if summary == "tests passed" else "hold"
    run = current_session().run
    stamp = 1700000000 if run.mode == "recorded" else 1700000001
    usage = {"input_tokens": 12 if run.mode == "recorded" else 13, "output_tokens": 1}
    messages = [{"role": "user", "content": summary}]

    def chat(*, model, messages):
        return {
            "object": "chat.completion",
            "id": "chatcmpl-" + run.id,
            "model": model,
            "created": stamp,
            "choices": [
                {"message": {"role": "assistant", "content": decision}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": usage["input_tokens"], "completion_tokens": 1},
        }

    def response(*, model, input):
        return {
            "object": "response",
            "id": "resp_" + run.id,
            "model": model,
            "created_at": stamp,
            "output": [
                {
                    "type": "message",
                    "id": "msg_" + run.id,
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": decision}],
                }
            ],
            "usage": usage,
        }

    def message(*, model, messages, max_tokens):
        return {
            "type": "message",
            "id": "msg_" + run.id,
            "model": model,
            "role": "assistant",
            "content": [{"type": "text", "text": decision}],
            "stop_reason": "end_turn",
            "usage": usage,
        }

    oa = instrument_openai(
        SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=chat)),
            responses=SimpleNamespace(create=response),
        )
    )
    claude = instrument_anthropic(SimpleNamespace(messages=SimpleNamespace(create=message)))
    oa.chat.completions.create(model="chat", messages=messages)
    oa.responses.create(model="responses", input=summary)
    answer = claude.messages.create(model="claude", messages=messages, max_tokens=10)
    return answer["content"][0]["text"]


def failed_edit():
    if agent() == "hold":
        raise RuntimeError("runner lost connection")


def unstable():
    agent()
    current_session().set_decision("hold")


@tool(effect="write")
def never_execute():
    raise AssertionError("live write")


def guarded():
    if agent() == "hold":
        never_execute()


def bypass():
    summary = build_summary()
    lane = channel()
    advise(model="fixture/summary", context={"summary": "tests passed", "channel": lane})
    return "ship" if summary == "tests passed" else "hold"


class Localization(TestCase):
    def setUp(self):
        self.store = ExecutionStore()
        self.addCleanup(self.store.close)

    def test_nominated_edits_include_an_inert_variable(self):
        report = investigate(self.store)
        self.assertEqual(
            [r["status"] for r in report["candidates"]], ["lead", "decision_unchanged"]
        )
        self.assertEqual(len(report["comparison"]["runs"]), 13)
        for item in report["candidates"]:
            self.assertEqual(
                [t["condition"] for t in item["trials"]],
                ["control", "sham", "edit", "edit", "sham", "control"],
            )
            self.assertTrue(all(t["excluded"] is None for t in item["trials"]))

    def test_fresh_provider_metadata_does_not_hide_a_lead_or_change_stored_outputs(self):
        c, q, e, _ = baseline(self.store)
        with trace("providers", store=self.store, metadata={"question": q.binding()}) as session:
            session.set_decision(provider_agent())
        root = session.run
        report = screen(
            self.store,
            root.id,
            client=c,
            question=q,
            evidence=e,
            agent=provider_agent,
            candidates={root.spans[0].id: "tests failed"},
        )
        (candidate,) = report["candidates"]
        self.assertEqual(candidate["status"], "lead")
        self.assertEqual(len(candidate["trials"]), 6)
        control = self.store.get_run(candidate["trials"][0]["run"])
        for original, fresh in zip(root.spans[1:], control.spans[1:], strict=True):
            self.assertNotEqual(original.output["id"], fresh.output["id"])
            self.assertNotEqual(original.output["usage"], fresh.output["usage"])
        self.assertEqual(control.spans[2].output["output"][0]["id"], "msg_" + control.id)

    def test_drift_in_payload_tool_arguments_and_unknown_envelopes_remains_visible(self):
        _, _, _, root = baseline(self.store)
        model = root.spans[2]
        for payload in (
            {"object": "chat.completion", "choices": [{"message": {"content": "ship"}}]},
            {"object": "response", "output": [{"type": "function_call", "arguments": "{}"}]},
            {"_provider": "openai", "output_text": "hold"},
            {
                "_provider": "anthropic",
                "content": [{"type": "tool_use", "input": {"id": 1, "usage": 2}}],
                "stop_reason": "tool_use",
            },
        ):
            output = {**payload, "id": "fresh", "usage": {"input_tokens": 10}}
            self.assertEqual(_comparison_output(replace(model, output=output)), payload)
            self.assertEqual(_comparison_output(replace(root.spans[0], output=output)), output)
        for output in (
            {"_provider": "openai", "id": "opaque", "usage": 42, "answer": "ship"},
            {"_provider": "other", "id": "opaque", "object": "chat.completion", "choices": []},
            {"id": "opaque", "type": "message", "content": []},
        ):
            self.assertEqual(_comparison_output(replace(model, output=output)), output)

    def test_raised_edit_preserves_controls_and_excludes_only_failed_trial(self):
        c, q, e, root = baseline(self.store)
        report = screen(
            self.store,
            root.id,
            client=c,
            question=q,
            evidence=e,
            agent=failed_edit,
            candidates={root.spans[0].id: "tests failed"},
        )
        (candidate,) = report["candidates"]
        self.assertEqual(candidate["status"], "inconclusive")
        self.assertEqual(candidate["reason"], "incomplete")
        self.assertEqual(
            [(t["condition"], t["excluded"]) for t in candidate["trials"]],
            [("control", None), ("sham", None), ("edit", "incomplete")],
        )
        row = report["comparison"]["runs"][-1]
        self.assertEqual(row["run"], candidate["trials"][-1]["run"])
        self.assertEqual(row["status"], "error")
        self.assertFalse(row["measured"])
        self.assertIn("runner lost connection", self.store.get_run(row["run"]).metadata["error"])

    def test_preflight_and_abstention_do_not_fork(self):
        c, q, e, root = baseline(self.store)
        opts = dict(client=c, evidence=e, agent=agent, question=q)
        for candidates in [
            {root.spans[0].id: "other", root.spans[2].id: "hold"},
            {"build_summary": "other"},
            {root.spans[0].id: "tests passed"},
        ]:
            with self.assertRaises(ValueError):
                screen(self.store, root.id, candidates=candidates, **opts)
        for known in (21, 25):
            result = screen(
                self.store,
                root.id,
                candidates={root.spans[0].id: "other"},
                **{**opts, "question": replace(q, known=known)},
            )
            self.assertEqual(result["status"], "abstained")
        self.assertEqual(len(self.store.list_runs()), 1)

    def test_abstain_on_drift_write_or_unchanged_model_input(self):
        c, q, e, root = baseline(self.store)
        for runner, reason in [
            (unstable, "control_drift"),
            (guarded, "incomplete"),
            (bypass, "no_changed_model_request"),
        ]:
            with self.subTest(runner=runner.__name__):
                report = screen(
                    self.store,
                    root.id,
                    client=c,
                    question=q,
                    evidence=e,
                    agent=runner,
                    candidates={root.spans[0].id: "different"},
                )
                self.assertEqual(report["candidates"][0]["status"], "inconclusive")
                self.assertEqual(report["candidates"][0]["reason"], reason)
