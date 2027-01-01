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

    def test_graphql_studio_mode_and_local_audit_run(self):
        import json as _json
        from vitryc import ExecutionStore, tool, trace

        @tool(kind="retrieval", effect="read")
        def fetch_order() -> dict:
            return {"amount_cents": 4200, "status": "delivered", "locale": "en-US"}

        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "audit.sqlite3"
            store = ExecutionStore(db)
            with trace("audit-target", store=store) as orig:
                order = fetch_order()
                orig.set_decision({"approved": True, "amount_cents": order["amount_cents"]})
            local_audit = mcp._audit_run(db, orig.run.id)
            self.assertEqual(local_audit["run_id"], orig.run.id)
            self.assertIn("attribution", local_audit)

        # Resolve Studio GraphQL endpoint + reject non-HTTP schemes
        target = mcp._resolve_studio_target(
            studio_url="https://studio.vitryc.app/",
            api_key="vitryc_test_secret_123",
            project="vitryc",
        )
        assert target is not None
        self.assertEqual(target.endpoint, "https://studio.vitryc.app/api/projects/vitryc/graphql")
        with self.assertRaises(ValueError):
            mcp._resolve_studio_target(studio_url="file:///etc/passwd")

        captured_headers: dict[str, str] = {}

        class _FakeResp:
            def __init__(self, payload: dict):
                self._raw = _json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._raw

        def _fake_urlopen(req, timeout=20):
            captured_headers.update(dict(req.header_items()))
            body = _json.loads(req.data.decode("utf-8"))
            q = body["query"]
            if "McpListRuns" in q:
                return _FakeResp({"data": {"runs": [{"id": "r1", "name": "ci-run", "mode": "recorded", "status": "ok", "decisionJson": '"clear"', "evidence_status": "clear", "parent_run_id": None, "span_count": 2, "latency_ms": 12.5, "started_at": "2027-01-01T00:00:00Z"}]}})
            if "McpInspectRun" in q:
                return _FakeResp({"data": {"run": {"id": "r1", "name": "ci-run", "mode": "recorded", "status": "ok", "parent_run_id": None, "forked_from_span_id": None, "decisionJson": '"clear"', "evidence_status": "clear", "latency_ms": 12.5, "started_at": "2027-01-01T00:00:00Z", "spans": [{"seq": 0, "id": "s0", "parent_id": None, "name": "fetch", "kind": "retrieval", "effect": "read", "status": "ok", "model": None, "overridden": False, "replayed_from_span_id": None, "inputJson": "{}", "outputJson": '{"ok":true}', "error": None}]}}})
            if "McpDiffRuns" in q:
                return _FakeResp({"data": {"compareRuns": {"original_run_id": "r1", "experiment_run_id": "r2", "mode": "fork", "forked_from_span_id": "s0", "replayed_steps": 1, "diverged_steps": 1, "fingerprint": "abc", "summaryJson": '{"decision":{"original":"a","experiment":"b"}}', "stepsJson": "[]"}}})
            if "McpSuggestFixes" in q:
                return _FakeResp({"data": {"suggestFixes": [{"span_id": "s0", "seq": 0, "name": "fetch", "kind": "retrieval", "effect": "read", "score": 90, "reasons": ["stale"], "currentOutputJson": '{"ok":false}', "suggestedOverrideJson": '{"ok":true}'}]}})
            if "McpAuditRun" in q:
                return _FakeResp({"data": {"auditRun": _json.dumps({"run_id": "r1", "ci_pass": True, "phase_counts": {"retrieve": 1}})}})
            raise AssertionError(f"Unexpected query: {q}")

        with patch.object(mcp, "urlopen", side_effect=_fake_urlopen):
            listed = mcp._gql_list_runs(target, limit=5)
            self.assertEqual(listed["backend"], "graphql")
            self.assertEqual(listed["runs"][0]["decision"], "clear")
            self.assertEqual(captured_headers.get("Authorization"), "Bearer vitryc_test_secret_123")
            self.assertNotIn("vitryc_test_secret_123", _json.dumps(listed))

            inspected = mcp._gql_inspect_run(target, "r1")
            self.assertEqual(inspected["spans"][0]["output"], {"ok": True})

            diffed = mcp._gql_diff_runs(target, "r1", "r2")
            self.assertEqual(diffed["summary"]["decision"]["experiment"], "b")

            sugg = mcp._gql_suggest_fixes(target, "r1", limit=3)
            self.assertEqual(sugg["suggestions"][0]["suggested_override"], {"ok": True})

            audited = mcp._gql_audit_run(target, "r1")
            self.assertTrue(audited["ci_pass"])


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
