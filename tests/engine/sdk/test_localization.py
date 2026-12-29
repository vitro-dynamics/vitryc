from dataclasses import replace
from unittest import TestCase

from examples.localize import investigate
from examples.release_agent import agent, baseline, build_summary, channel, advise
from vitryc.execution import ExecutionStore, current_session, tool
from vitryc.sdk.localization import screen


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
