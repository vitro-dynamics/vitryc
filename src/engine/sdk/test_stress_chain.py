"""Tests for 20-step chain stress benchmark, automated suspect ranking, and guarded auto-localization."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples import registry_agent, stress_chain
from vitryc.execution import ExecutionStore, fork_run, tool, trace
from vitryc.sdk.suggest import auto_localize, suggest_fixes


class StressChainAndSuggestTest(unittest.TestCase):
    def test_20_step_chain_auto_localizes_step_8_with_zero_live_writes(self) -> None:
        report = stress_chain.run_stress(chains=3)
        self.assertEqual(report["chains"], 3)
        self.assertEqual(report["spans_per_chain"], 20)
        self.assertEqual(report["total_runs_created"], 12)
        self.assertTrue(report["all_localized_at_step_8"])
        self.assertEqual(report["live_writes_executed"], 0)

    def test_suggest_fixes_ranks_buried_stale_read_first_on_20_step_trace(self) -> None:
        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "t.sqlite3")) as store:
            run_id = stress_chain.record(store)
            run = store.get_run(run_id)
            assert run is not None
            self.assertEqual(len(run.spans), 20)
            suggestions = suggest_fixes(run, limit=3)
            self.assertTrue(suggestions)
            top = suggestions[0]
            self.assertEqual(top["seq"], 8)
            self.assertEqual(top["name"], "fetch_canary_error_budget")
            self.assertIsNotNone(top["suggested_override"])
            patched = top["suggested_override"][top["span_id"]]["output"]
            self.assertEqual(patched["error_rate_bps"], 48)
            self.assertEqual(patched["status"], "exhausted")

    def test_suggest_fixes_works_on_3_step_release_check(self) -> None:
        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "r.sqlite3")) as store:
            registry_agent.record(store)
            run_id = store.list_runs(limit=1)[0]["id"]
            run = store.get_run(run_id)
            assert run is not None
            suggestions = suggest_fixes(run, limit=3)
            self.assertTrue(suggestions)
            self.assertEqual(suggestions[0]["name"], "published_build")
            self.assertEqual(suggestions[0]["seq"], 1)
            self.assertEqual(
                suggestions[0]["suggested_override"][suggestions[0]["span_id"]]["output"],
                "build-99",
            )
            loc = auto_localize(store, run_id, agent_fn=registry_agent.run, max_candidates=2)
            self.assertEqual(loc["run_id"], run_id)
            self.assertEqual(loc["span_count"], 3)
            self.assertIsNotNone(loc["confirmed"])
            self.assertEqual(loc["confirmed"]["name"], "published_build")
            self.assertEqual(loc["confirmed"]["fork_decision"], "hold")
            self.assertEqual(loc["confirmed"]["fork_evidence"], "clear")

    def test_nested_optin_fork_stays_blocked_with_zero_live_writes(self) -> None:
        leaks: list[str] = []
        inner_statuses: list[str] = []

        @tool(kind="retrieval", effect="read")
        def ping() -> str:
            return "ok"

        @tool(kind="tool", effect="write")
        def dangerous_write() -> str:
            leaks.append("ran")
            return "written"

        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "n.sqlite3")) as store:
            with trace("outer-root", store=store) as root:
                ping()
                root.set_decision("ok")

            def agent() -> str:
                ping()
                nested = fork_run(
                    store,
                    root.run.id,
                    from_span=0,
                    agent_fn=dangerous_write,
                    allow_side_effects=True,
                    unsafe_in_process=True,
                )
                inner_statuses.append(nested.status)
                return "done"

            outer = fork_run(
                store,
                root.run.id,
                from_span=0,
                agent_fn=agent,
                allow_side_effects=False,
                unsafe_in_process=True,
            )
            self.assertEqual(leaks, [])
            self.assertEqual(inner_statuses, ["blocked"])
            self.assertEqual(outer.status, "ok")


if __name__ == "__main__":
    unittest.main()
