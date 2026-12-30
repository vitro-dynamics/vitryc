"""LangChain callbacks: real local runnables and graphs when installed, never a provider."""

from __future__ import annotations

import asyncio
from importlib.util import find_spec
import json
import subprocess
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

from vitryc.integrations import langchain
from vitryc.integrations.langchain import observe_langchain

PRIVATE = "private-example-do-not-export"
INSTALLED = all(find_spec(name) for name in ("langchain_core", "langgraph"))


class StandardLibraryChecks(unittest.TestCase):
    """Run without the optional packages, using a plain object as the callback base."""

    def setUp(self) -> None:
        base = patch.object(langchain, "_handler_base", return_value=object)
        base.start()
        self.addCleanup(base.stop)

    def test_import_is_lazy(self) -> None:
        code = (
            "import sys, vitryc.integrations.langchain; "
            "sys.exit(any(m.split('.')[0] in ('langchain_core', 'langgraph') for m in sys.modules))"
        )
        self.assertEqual(subprocess.run([sys.executable, "-c", code]).returncode, 0)

    def test_payloads_and_unlisted_names_are_not_kept(self) -> None:
        with observe_langchain("run-1", source="test", labels={"known": "lookup"}) as capture:
            events = capture.callbacks[0]
            events.on_tool_start({"name": "known"}, PRIVATE, run_id=1, metadata={"k": PRIVATE})
            events.on_tool_end(SimpleNamespace(status="error", content=PRIVATE), run_id=1)
            events.on_chain_start(None, {"q": PRIVATE}, run_id=2, name=PRIVATE, tags=[PRIVATE])
            events.on_chain_error(RuntimeError(PRIVATE), run_id=2)
            events.on_llm_start({"name": PRIVATE}, [PRIVATE], run_id=3)
            events.on_llm_end(
                SimpleNamespace(generations=[[SimpleNamespace(text=PRIVATE)]]), run_id=3
            )
        result = capture.export()
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertEqual(
            [(s["name"], s["status"], s["input_tokens"]) for s in result["spans"]],
            [("lookup", "error", None), ("step-2", "error", None), ("model-3", "ok", None)],
        )

    def test_incomplete_runs_are_never_exported_as_success(self) -> None:
        with observe_langchain("run-1", source="test") as capture:
            capture.callbacks[0].on_chain_start(None, {}, run_id=1)
            with self.assertRaises(RuntimeError):
                capture.export()
        self.assertEqual(capture.export()["status"], "error")
        with observe_langchain("run-2", source="test") as capture:
            for key in range(257):
                capture.callbacks[0].on_chain_start(None, {}, run_id=key)
                capture.callbacks[0].on_chain_end({}, run_id=key)
        with self.assertRaisesRegex(ValueError, "256"):
            capture.export()
        with observe_langchain("run-3", source="test") as capture:
            pass
        with self.assertRaises(ValueError):
            capture.export()

    def test_unsafe_labels_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            with observe_langchain("run-1", source="test", labels={"a": "not safe"}):
                self.fail("Expected label validation before the host runs")


class MissingPackageChecks(unittest.TestCase):
    def test_missing_package_explains_what_to_install(self) -> None:
        with patch.object(langchain, "import_module", side_effect=ModuleNotFoundError):
            with self.assertRaisesRegex(ImportError, "Install langchain-core"):
                with observe_langchain("run-1", source="test"):
                    self.fail("Expected the import error before the host runs")


@unittest.skipUnless(INSTALLED, "needs langchain-core and langgraph")
class InstalledPackageChecks(unittest.TestCase):
    def setUp(self) -> None:
        from langsmith import tracing_context

        tracing = tracing_context(enabled=False)
        tracing.__enter__()
        self.addCleanup(tracing.__exit__, None, None, None)

    @staticmethod
    def model() -> Any:
        from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
        from langchain_core.messages import AIMessage

        usage = {"input_tokens": 21, "output_tokens": 8, "total_tokens": 29}
        return GenericFakeChatModel(messages=iter([AIMessage(PRIVATE, usage_metadata=usage)]))

    def test_example_records_success_and_a_recovered_failure(self) -> None:
        from examples.integrations.langchain_graph import example

        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "vitryc.json"
            labels = {k: k for k in ("support-graph", "gather", "write", "lookup", "fallback")}
            labels["GenericFakeChatModel"] = "local-model"
            config.write_text(json.dumps({"langchain": {"labels": labels}}))
            good, recovered = example(config=config), example(config=config, failure=True)
        self.assertEqual((good["status"], recovered["status"]), ("ok", "error"))
        self.assertEqual(
            [s["name"] for s in good["spans"]],
            ["support-graph", "gather", "step-3", "lookup", "write", "local-model"],
        )
        failed = [s["name"] for s in recovered["spans"] if s["status"] == "error"]
        self.assertEqual(failed, ["lookup"])
        self.assertIn("fallback", [s["name"] for s in recovered["spans"]])
        self.assertEqual(good["spans"][-1]["input_tokens"], 24)
        self.assertNotIn("synthetic", json.dumps([good, recovered]))

    def test_runnable_sync_async_and_host_error(self) -> None:
        from langchain_core.runnables import RunnableLambda

        with observe_langchain("sync", source="test") as capture:
            (RunnableLambda(lambda x: x) | self.model()).invoke(
                PRIVATE, {"callbacks": capture.callbacks}
            )
        result = capture.export()
        self.assertEqual([s["kind"] for s in result["spans"]], ["step", "step", "model"])
        self.assertEqual(result["spans"][-1]["output_tokens"], 8)
        self.assertNotIn(PRIVATE, json.dumps(result))

        with observe_langchain("async", source="test") as capture:
            asyncio.run(self.model().ainvoke(PRIVATE, {"callbacks": capture.callbacks}))
        self.assertEqual(capture.export()["spans"][0]["input_tokens"], 21)

        def broken(_: object) -> None:
            raise LookupError(PRIVATE)

        with self.assertRaises(LookupError):
            with observe_langchain("broken", source="test") as capture:
                RunnableLambda(broken).invoke(1, {"callbacks": capture.callbacks})
        result = capture.export()
        self.assertEqual((result["status"], result["spans"][0]["status"]), ("error", "error"))
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_graph_parallel_branches_interrupt_and_resume(self) -> None:
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.graph import START, StateGraph
        from langgraph.types import Command, interrupt

        builder = StateGraph(dict)
        for name in ("left", "right"):
            builder.add_node(name, lambda _: None)
            builder.add_edge(START, name)
        builder.add_node("approve", lambda _: {"answer": interrupt(PRIVATE)})
        builder.add_edge(["left", "right"], "approve")
        graph = builder.compile(checkpointer=InMemorySaver())
        labels = {name: name for name in ("left", "right", "approve")}
        config = {"configurable": {"thread_id": PRIVATE}}
        names = []
        for run, value in (("pause", {"q": PRIVATE}), ("resume", Command(resume=PRIVATE))):
            with observe_langchain(run, source="test", labels=labels) as capture:
                graph.invoke(value, {**config, "callbacks": capture.callbacks})
            result = capture.export()
            self.assertEqual(result["status"], "ok")
            self.assertNotIn(PRIVATE, json.dumps(result))
            names.append(sorted(s["name"] for s in result["spans"]))
        self.assertEqual(names, [["approve", "left", "right", "step-1"], ["approve", "step-1"]])


if __name__ == "__main__":
    unittest.main()
