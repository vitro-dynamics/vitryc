from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from vitryc.execution import trace
from vitryc.integrations.providers import instrument_openai

from examples.model_matrix import run
from examples.release_agent import agent, baseline, build_summary, channel, advise
from vitryc.execution import ExecutionStore
from vitryc.sdk.experiments import model_matrix


def drift():
    build_summary()
    channel()
    return advise(model="fixture/summary", context={"summary": "different"})


def provider_agent():
    def create(*, model, messages):
        return {
            "model": model + "-snapshot",
            "id": uuid4().hex,
            "answer": "ship" if model == "a" else "hold",
        }

    client = instrument_openai(
        SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    )
    return client.chat.completions.create(
        model="a", messages=[{"role": "user", "content": "Release?"}]
    )["answer"]


class Matrix(TestCase):
    def setUp(self):
        self.store = ExecutionStore()
        self.addCleanup(self.store.close)

    def test_provider_receives_keyword_not_just_a_changed_trace_label(self):
        client, q, evidence, _ = baseline(self.store)
        with trace("adapter", store=self.store, metadata={"question": q.binding()}) as session:
            session.set_decision(provider_agent())
        result = model_matrix(
            self.store,
            session.run.id,
            agent=provider_agent,
            span_id=session.run.spans[0].id,
            models=["b"],
            client=client,
            question=q,
            evidence=evidence,
        )
        self.assertEqual([t["reported"] for t in result["trials"]], ["a-snapshot", "b-snapshot"])
        self.assertEqual(result["comparison"]["runs"][-1]["decision"], "hold")

    def test_actual_requests_and_unknowns(self):
        result = run(self.store)
        self.assertFalse(result["stopped"])
        rows = result["comparison"]["runs"][1:]
        self.assertEqual([r["support"] for r in rows], ["contradicted", "supported", "unknown"] * 2)
        for t, row in zip(result["trials"], rows, strict=True):
            self.assertIsNone(t["excluded"])
            branch = self.store.get_run(t["run"])
            self.assertEqual(branch.spans[2].input["kwargs"]["model"], t["requested"])
            self.assertEqual(row["replayed"], 2)
            self.assertEqual(row["changed"]["path"], not t["control"])

    def test_bad_plan_makes_no_calls_and_control_drift_stops_calls(self):
        client, q, evidence, root = baseline(self.store)
        args = dict(
            span_id=root.spans[2].id,
            models=["fixture/hold"],
            client=client,
            question=q,
            evidence=evidence,
            agent=agent,
        )
        for bad in [
            dict(span_id="advise"),
            dict(span_id=root.spans[0].id),
            dict(repeats=True),
            dict(models=["fixture/summary"]),
            dict(models=["a", "a"]),
        ]:
            with self.assertRaises(ValueError):
                model_matrix(self.store, root.id, **{**args, **bad})
        self.assertEqual(len(self.store.list_runs()), 1)
        result = model_matrix(self.store, root.id, **{**args, "agent": drift})
        self.assertTrue(result["stopped"])
        self.assertEqual(len(result["trials"]), 1)
        self.assertEqual(result["trials"][0]["excluded"], "input_drift")
