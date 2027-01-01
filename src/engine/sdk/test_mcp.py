"""Core checks need only the standard library; exercise stdio when the MCP SDK is present."""

from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from importlib.util import find_spec
from io import StringIO
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from vitryc import Vitryc
from vitryc.integrations import mcp


class ToolTests(unittest.TestCase):
    def test_example_and_supplied_trace_are_distinct(self):
        allowed = ("publish",)
        self.assertEqual(
            [mcp._verify(allowed, "publish", 20, k)["status"] for k in (21, 25, 30)],
            ["unknown", "clear", "violation"],
        )
        _, _, trace = Vitryc.starter("publish")
        trace["events"].pop()
        result = mcp._verify(allowed, "publish", 20, 30, trace)
        self.assertEqual(result["status"], "clear")
        self.assertNotIn("events", result)
        for bad in ({}, {**trace, "policies": {}}, {**trace, "events": "trace.json"}):
            with self.assertRaises(ValueError):
                mcp._verify(allowed, "publish", 20, 25, bad)

    def test_reject_paths_disabled_starters_and_bad_cutoffs_before_loading(self):
        with patch.object(Vitryc, "starter") as starter:
            for name in ("../publish.json", "/tmp/custom.json", "refund-dispute"):
                with self.assertRaises(ValueError):
                    mcp._verify(("publish",), name, 20, 25)
            for at, known in ((True, 25), (-1, 25), (20, 19), (20, 2**53)):
                with self.assertRaises(ValueError):
                    mcp._verify(("publish",), "publish", at, known)
            starter.assert_not_called()

    @patch.dict(os.environ, clear=True)
    def test_missing_sdk_keeps_stdout_clean(self):
        out, err = StringIO(), StringIO()
        missing = ModuleNotFoundError(name="mcp")
        with patch.object(mcp, "import_module", side_effect=missing):
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(mcp.main(), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("pip install", err.getvalue())

    def test_execution_store_mcp_inspection_and_diff_tools(self):
        from vitryc import ExecutionStore, fork_run, tool, trace

        @tool(kind="retrieval", effect="read")
        def read_flag() -> str:
            return "stale"

        @tool(kind="tool", effect="write")
        def emit_action(val: str) -> str:
            return f"wrote:{val}"

        def agent() -> str:
            v = read_flag()
            return "hold" if v == "fresh" else emit_action(v)

        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "traces.sqlite3"
            store = ExecutionStore(db)
            with trace("mcp-agent", store=store) as orig:
                orig.set_decision(agent())
            fork = fork_run(
                store,
                orig.run.id,
                from_span="read_flag",
                overrides={"read_flag": {"output": "fresh"}},
                agent_fn=agent,
                unsafe_in_process=True,
            )

            listed = mcp._list_runs(db, limit=10)
            self.assertEqual(listed["count"], 2)
            self.assertEqual({r["id"] for r in listed["runs"]}, {orig.run.id, fork.id})

            inspected = mcp._inspect_run(db, fork.id)
            self.assertEqual(inspected["decision"], "hold")
            self.assertEqual(inspected["parent_run_id"], orig.run.id)
            self.assertTrue(inspected["spans"][0]["overridden"])

            diff = mcp._diff_runs(db, orig.run.id, fork.id)
            self.assertEqual(diff["summary"]["decision"]["original"], "wrote:stale")
            self.assertEqual(diff["summary"]["decision"]["experiment"], "hold")

            suggestions = mcp._suggest_fixes(db, orig.run.id, limit=3)
            self.assertEqual(suggestions["run_id"], orig.run.id)
            self.assertGreaterEqual(len(suggestions["suggestions"]), 1)
            self.assertEqual(suggestions["suggestions"][0]["name"], "read_flag")

            # Verify Postgres DSN masking never leaks passwords in MCP payloads
            masked = mcp._safe_db_label("postgresql://admin:supersecret@db.internal:5432/vitryc?sslmode=require")
            self.assertEqual(masked, "postgresql://db.internal:5432/vitryc")
            self.assertNotIn("supersecret", masked)

            with patch.dict(os.environ, {"VITRYC_STUDIO_DSN": "postgresql://u:p@localhost:5432/vitryc"}, clear=False):
                resolved = mcp._resolve_db_target(None)
                self.assertEqual(resolved, "postgresql://u:p@localhost:5432/vitryc")

            with self.assertRaises(ValueError):
                mcp._list_runs(db, limit=0)
            with self.assertRaises(ValueError):
                mcp._suggest_fixes(db, orig.run.id, limit=0)
            with self.assertRaises(KeyError):
                mcp._inspect_run(db, "missing-run-id")

    def test_coding_delivery_and_policy_evaluation_mcp_tools(self):
        from vitryc.integrations import coding as coding_audit

        bundle = coding_audit.example()
        ok = mcp._verify_coding_delivery(bundle)
        self.assertEqual(ok["status"], "clear")
        self.assertNotIn("doc", ok)

        # Out-of-scope file modification must fail closed as a violation
        bad_bundle = {
            **bundle,
            "repository": {
                **bundle["repository"],
                "paths": ["argus/history.py", "secrets/prod.env"],
            },
        }
        bad = mcp._verify_coding_delivery(bad_bundle)
        self.assertEqual(bad["status"], "violation")

        verdict_ok = mcp._evaluate_policy_rules(
            {"suppression_directives": {"max": 0}, "status": "verified"},
            {"suppression_directives": 0, "status": "verified"},
        )
        self.assertEqual(verdict_ok["status"], "clear")

        verdict_missing = mcp._evaluate_policy_rules(
            {"suppression_directives": {"max": 0}, "status": "verified"},
            {"suppression_directives": 0},
        )
        self.assertEqual(verdict_missing["status"], "unknown")


@unittest.skipUnless(find_spec("mcp"), "Optional MCP SDK not installed")
class StdioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sdk = import_module("mcp")
        self.stdio = import_module("mcp.client.stdio")

    async def test_client_session(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "vitryc.json"
            config.write_text('{"starters": ["publish"]}', encoding="utf-8")
            params = self.sdk.StdioServerParameters(
                command=sys.executable,
                args=["-B", "-m", "vitryc.integrations.mcp", "--config", str(config)],
                env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
            )
            async with self.stdio.stdio_client(params) as streams:
                async with self.sdk.ClientSession(*streams) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertCountEqual(
                        [t.name for t in tools],
                        [
                            "list_starters",
                            "verify_example",
                            "verify_trace",
                            "verify_coding_delivery",
                            "evaluate_policy_rules",
                        ],
                    )
                    self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                    names = await session.call_tool("list_starters", {})
                    self.assertEqual(names.structuredContent, {"starters": ["publish"]})
                    args = {"starter": "publish", "at": 20, "known": 25}
                    example = await session.call_tool("verify_example", args)
                    self.assertEqual(example.structuredContent["status"], "clear")
                    self.assertEqual(example.structuredContent["source"], "example")
                    trace = {"run": "caller", "model": "test", "events": []}
                    result = await session.call_tool("verify_trace", {**args, "trace": trace})
                    self.assertEqual(result.structuredContent["status"], "unknown")
                    self.assertEqual(result.structuredContent["source"], "trace")
                    for change in ({"starter": "cold-chain"}, {"at": True}, {"trace": None}):
                        bad = await session.call_tool(
                            "verify_trace", {**args, "trace": trace, **change}
                        )
                        self.assertTrue(bad.isError)
