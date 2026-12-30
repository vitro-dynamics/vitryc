"""Tests for 1-line vitryc.wrap() drop-in overrides and external log sink connectors/importers."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
from typing import Any
import unittest

import vitryc
from vitryc import (
    DatadogLogSink,
    ExecutionStore,
    HttpLogSink,
    JsonlSink,
    LangfuseSink,
    OtlpLogSink,
    Policy,
    PolicyViolationError,
    Rule,
    fork_run,
    import_trace_to_store,
    trace,
    wrap,
)


@dataclass
class FakeLangChainTool:
    name: str
    func: Any


@dataclass
class FakeOpenAIAgentTool:
    name: str
    on_invoke_tool: Any


class FakeCrewAITool:
    def __init__(self, name: str, fn: Any) -> None:
        self.name = name
        self._fn = fn

    def _run(self, *args: Any, **kwargs: Any) -> Any:
        return self._fn(*args, **kwargs)


class FakeFrameworkAgent:
    name = "support-agent"

    def __init__(self, tools: list[Any]) -> None:
        self.tools = tools

    def run(self, order_id: str) -> str:
        order = self.tools[0].func(order_id)
        if order["paid_cents"] <= 5000:
            self.tools[1].on_invoke_tool({}, json.dumps({"order_id": order_id}))
            return "refunded"
        return "escalated"


class WrapAndLogSinksTest(unittest.TestCase):
    def test_one_line_wrap_on_mixed_framework_tools_with_glob_overrides_and_fail_closed_default(self) -> None:
        writes: list[str] = []

        lc_read = FakeLangChainTool(name="get_order", func=lambda oid: {"id": oid, "paid_cents": 4200})
        oai_write = FakeOpenAIAgentTool(
            name="issue_refund",
            on_invoke_tool=lambda ctx, args: (writes.append(args), {"ok": True})[1],
        )
        crew_unlisted = FakeCrewAITool(
            name="delete_account",
            fn=lambda uid: (writes.append(uid), {"deleted": uid})[1],
        )

        # Single 1-line wrap with glob overrides; unlisted tools default fail-closed ("unknown")!
        wrapped_tools = wrap(
            [lc_read, oai_write, crew_unlisted],
            read=["get_*"],
            write=["issue_*"],
        )

        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "w.sqlite3")) as store:
            def flow() -> str:
                order = wrapped_tools[0].func("ord_1")
                wrapped_tools[1].on_invoke_tool({}, json.dumps(order))
                return "refunded"

            with trace("mixed-tools", store=store) as orig:
                orig.set_decision(flow())
            self.assertEqual(len(writes), 1)
            writes.clear()

            # Guarded fork reuses get_order and blocks issue_refund automatically (0 live writes)
            forked = fork_run(
                store,
                orig.run.id,
                from_span=0,
                agent_fn=flow,
                allow_side_effects=False,
                unsafe_in_process=True,
            )
            self.assertEqual(writes, [])
            self.assertEqual(forked.status, "blocked")

            # Unlisted tool (delete_account) also stays fail-closed ("unknown" -> blocked)
            def flow_unlisted() -> str:
                wrapped_tools[0].func("ord_1")
                wrapped_tools[2]._run("user_9")
                return "deleted"

            unlisted_fork = fork_run(
                store,
                orig.run.id,
                from_span=0,
                agent_fn=flow_unlisted,
                allow_side_effects=False,
                unsafe_in_process=True,
            )
            self.assertEqual(writes, [])
            self.assertEqual(unlisted_fork.status, "blocked")

    def test_one_line_wrap_agent_container_records_and_fans_out_to_log_sinks(self) -> None:
        writes: list[str] = []
        raw_agent = FakeFrameworkAgent(
            tools=[
                FakeLangChainTool(name="get_order", func=lambda oid: {"id": oid, "paid_cents": 4200}),
                FakeOpenAIAgentTool(
                    name="issue_refund",
                    on_invoke_tool=lambda ctx, args: (writes.append(args), {"refunded": True})[1],
                ),
            ]
        )
        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "a.sqlite3")) as store:
            jsonl_path = Path(tmp) / "events.jsonl"
            alerts_path = Path(tmp) / "alerts.jsonl"
            agent = vitryc.wrap(
                raw_agent,
                read=["get_*"],
                write=["issue_*"],
                store=store,
                sinks=[
                    JsonlSink(jsonl_path),
                    JsonlSink(alerts_path, only_alerts=True),
                ],
            )
            decision = agent.run("ord_42")
            self.assertEqual(decision, "refunded")
            runs = store.list_runs()
            self.assertEqual(len(runs), 1)
            lines = [json.loads(line) for line in jsonl_path.read_text().splitlines() if line.strip()]
            self.assertGreaterEqual(len(lines), 2)
            # Clean ok run triggers zero alert-only sink lines
            self.assertFalse(alerts_path.exists())

    def test_otlp_datadog_and_langfuse_log_sinks_deliver_native_payloads(self) -> None:
        received: list[tuple[str, dict[str, str], Any]] = []

        class Collector(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                received.append((self.path, dict(self.headers.items()), body))
                self.send_response(200)
                self.end_headers()

        srv = HTTPServer(("127.0.0.1", 0), Collector)
        port = srv.server_address[1]
        thread = Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            otlp = OtlpLogSink(f"{base}/v1/logs", service="payments-agent", fail_open=False)
            dd = DatadogLogSink(
                "dd_test_key",
                endpoint=f"{base}/api/v2/logs",
                service="payments-agent",
                only_alerts=True,
                fail_open=False,
            )
            lf = LangfuseSink("pk_test", "sk_test", host=base, fail_open=False)

            ok_event = {"type": "span.finished", "run_id": "run_1", "status": "ok"}
            alert_event = {
                "type": "span.blocked",
                "run_id": "run_1",
                "status": "blocked",
                "evidence_status": "violation",
                "name": "issue_refund",
            }
            otlp(alert_event)
            dd(ok_event)  # skipped because only_alerts=True
            dd(alert_event)
            lf(alert_event)

            self.assertEqual(len(received), 3)
            # 1. OTLP resourceLogs envelope
            self.assertEqual(received[0][0], "/v1/logs")
            self.assertIn("resourceLogs", received[0][2])
            self.assertEqual(
                received[0][2]["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["severityText"],
                "ERROR",
            )
            # 2. Datadog intake v2 with DD-API-KEY & status=error
            self.assertEqual(received[1][0], "/api/v2/logs")
            self.assertEqual(received[1][1].get("Dd-Api-Key"), "dd_test_key")
            self.assertEqual(received[1][2][0]["status"], "error")
            # 3. Langfuse ingestion batch with Basic auth
            self.assertEqual(received[2][0], "/api/public/ingestion")
            self.assertTrue(str(received[2][1].get("Authorization", "")).startswith("Basic "))
            self.assertEqual(received[2][2]["batch"][0]["body"]["level"], "ERROR")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_import_otlp_and_langfuse_traces_into_local_store(self) -> None:
        otlp_export = {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "spanId": "sp1",
                                    "name": "fetch_balance",
                                    "status": {"code": 1},
                                    "attributes": [
                                        {"key": "vitryc.effect", "value": {"stringValue": "read"}},
                                        {"key": "output", "value": {"stringValue": "stale-balance"}},
                                    ],
                                },
                                {
                                    "spanId": "sp2",
                                    "name": "send_wire",
                                    "status": {"code": 2},
                                    "attributes": [
                                        {"key": "vitryc.effect", "value": {"stringValue": "write"}},
                                    ],
                                },
                            ]
                        }
                    ]
                }
            ]
        }
        lf_export = {
            "id": "lf_trace_99",
            "name": "prod-refund-agent",
            "output": "approved",
            "observations": [
                {"id": "o1", "type": "SPAN", "name": "read_policy", "output": {"limit": 2000}},
                {"id": "o2", "type": "GENERATION", "name": "decide", "model": "claude-sonnet-4-6", "output": "approved"},
            ],
        }
        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "imp.sqlite3")) as store:
            r1 = import_trace_to_store(store, otlp_export, name="prod-wire-incident")
            r2 = import_trace_to_store(store, lf_export)
            self.assertEqual(len(r1.spans), 2)
            self.assertEqual(r1.status, "error")
            self.assertEqual(r2.name, "prod-refund-agent")
            self.assertEqual(len(r2.spans), 2)
            self.assertEqual(r2.spans[1].kind, "model")
            self.assertEqual(len(store.list_runs()), 2)

    def test_one_line_wrap_policy_block_and_alert_modes_with_sink_alerts(self) -> None:
        wire_policy = Policy(
            Rule.le("Wire within daily limit", "amount_cents", "daily_limit"),
            Rule.eq("Account verified", "kyc_status", "required_kyc"),
            known={"daily_limit": 500_000, "required_kyc": "verified"},
        )
        writes: list[int] = []
        alerts: list[dict[str, Any]] = []

        def get_account(acct: str) -> dict[str, Any]:
            return {"account": acct, "kyc_status": "verified"}

        def send_wire(*, amount_cents: int) -> dict[str, Any]:
            writes.append(amount_cents)
            return {"wired": amount_cents}

        with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "p.sqlite3")) as store:
            alert_file = Path(tmp) / "policy-alerts.jsonl"
            # 1. enforce="block" (default) blocks live write on violation and fires alert sink
            tools = wrap(
                {"get_account": get_account, "send_wire": send_wire},
                read=["get_*"],
                write=["send_*"],
                policy=wire_policy,
                enforce="block",
                sinks=[JsonlSink(alert_file, only_alerts=True), alerts.append],
            )
            with trace("wire-blocked", store=store) as blocked_run:
                tools["get_account"]("acct_1")
                with self.assertRaises(PolicyViolationError) as ctx:
                    tools["send_wire"](amount_cents=750_000)
                self.assertEqual(ctx.exception.status, "violation")
                self.assertIn("Wire within daily limit", str(ctx.exception))
            self.assertEqual(writes, [])  # 0 live wires executed!
            stored = store.get_run(blocked_run.run.id)
            assert stored is not None
            self.assertEqual(stored.evidence_status, "violation")
            alert_lines = [json.loads(ln) for ln in alert_file.read_text().splitlines() if ln.strip()]
            self.assertEqual(len(alert_lines), 1)
            self.assertEqual(alert_lines[0]["event"], "policy.violation")
            self.assertEqual(alert_lines[0]["payload"]["failed"], ["Wire within daily limit"])

            # 2. Valid wire passes policy ("clear") and executes live
            with trace("wire-ok", store=store) as ok_run:
                tools["get_account"]("acct_1")
                out = tools["send_wire"](amount_cents=250_000)
                self.assertEqual(out["wired"], 250_000)
            self.assertEqual(writes, [250_000])
            stored_ok = store.get_run(ok_run.run.id)
            assert stored_ok is not None
            self.assertEqual(stored_ok.evidence_status, "clear")

            # 3. Missing required fact fails closed as "unknown" and blocks
            writes.clear()
            with trace("wire-unknown", store=store) as unk_run:
                with self.assertRaises(PolicyViolationError) as unk_ctx:
                    tools["send_wire"](amount_cents=100_000)  # kyc_status missing!
                self.assertEqual(unk_ctx.exception.status, "unknown")
            self.assertEqual(writes, [])
            stored_unk = store.get_run(unk_run.run.id)
            assert stored_unk is not None
            self.assertEqual(stored_unk.evidence_status, "unknown")

            # 4. enforce="alert" (shadow mode) fires alert + records violation without halting
            shadow_events: list[dict[str, Any]] = []
            shadow_tools = wrap(
                {"get_account": get_account, "send_wire": send_wire},
                read=["get_*"],
                write=["send_*"],
                policy=wire_policy,
                enforce="alert",
                sink=shadow_events.append,
            )
            with trace("wire-shadow", store=store) as shadow_run:
                shadow_tools["get_account"]("acct_1")
                shadow_tools["send_wire"](amount_cents=900_000)
            self.assertEqual(writes, [900_000])
            self.assertEqual(shadow_events[-1]["type"], "policy.violation")
            stored_shadow = store.get_run(shadow_run.run.id)
            assert stored_shadow is not None
            self.assertEqual(stored_shadow.evidence_status, "violation")

    def test_wrap_async_tools_dataclass_pydantic_and_json_dict_policy(self) -> None:
        @dataclass
        class AccountFact:
            kyc_status: str
            customer_email: str

        class WireRequest:
            """Duck-typed Pydantic v2 model exposing .model_dump()."""

            def __init__(self, amount_cents: int, currency: str) -> None:
                self._amount = amount_cents
                self._currency = currency

            def model_dump(self) -> dict[str, Any]:
                return {"amount_cents": self._amount, "currency": self._currency}

        json_policy = {
            "rules": [
                ["Wire within $5k", "le", "amount_cents", "cap"],
                ["Account verified", "eq", "kyc_status", "req"],
                ["Allowed currency", "in", "currency", "currencies"],
            ],
            "known": {"cap": 500_000, "req": "verified", "currencies": ["USD", "EUR"]},
        }
        writes: list[int] = []

        async def get_account(acct: str) -> AccountFact:
            await asyncio.sleep(0)
            return AccountFact(kyc_status="verified", customer_email=f"{acct}@example.com")

        async def send_wire(req: WireRequest) -> dict[str, Any]:
            await asyncio.sleep(0)
            dumped = req.model_dump()
            writes.append(dumped["amount_cents"])
            return {"wired": dumped["amount_cents"]}

        tools = wrap(
            {"get_account": get_account, "send_wire": send_wire},
            read=["get_*"],
            write=["send_*"],
            policy=json_policy,
            enforce="block",
        )

        async def run_both() -> None:
            with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "async.sqlite3")) as store:
                with trace("async-block", store=store):
                    await tools["get_account"]("acct_9")
                    with self.assertRaises(PolicyViolationError) as ctx:
                        await tools["send_wire"](WireRequest(900_000, "USD"))
                    self.assertIn("Wire within $5k", str(ctx.exception))
                self.assertEqual(writes, [])

                with trace("async-ok", store=store):
                    await tools["get_account"]("acct_9")
                    res = await tools["send_wire"](WireRequest(125_000, "USD"))
                    self.assertEqual(res["wired"], 125_000)
                self.assertEqual(writes, [125_000])

        asyncio.run(run_both())

    def test_async_http_sink_never_blocks_hot_path_and_flushes_cleanly(self) -> None:
        received: list[Any] = []

        class SlowCollector(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                time.sleep(0.35)
                received.append(body)
                self.send_response(200)
                self.end_headers()

        srv = HTTPServer(("127.0.0.1", 0), SlowCollector)
        port = srv.server_address[1]
        thread = Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        sink = HttpLogSink(f"http://127.0.0.1:{port}/ingest", fail_open=True, timeout=2.0)
        try:
            t0 = time.monotonic()
            sink({"type": "policy.violation", "run_id": "run_async_1", "status": "blocked"})
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            # Enqueueing onto background worker must not wait on the 350ms collector
            self.assertLess(elapsed_ms, 100.0)
            self.assertTrue(sink.flush(timeout=3.0))
            self.assertEqual(len(received), 1)
        finally:
            sink.close()
            srv.shutdown()
            srv.server_close()

    def test_concurrent_multithreaded_sqlite_store_writes_never_lock_fail(self) -> None:
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "concurrent.sqlite3"

            def worker(worker_id: int) -> list[str]:
                saved: list[str] = []
                with closing(ExecutionStore(db_path)) as store:
                    for i in range(5):
                        with trace(f"worker-{worker_id}-{i}", store=store) as sess:
                            sess.set_decision({"worker": worker_id, "step": i})
                        saved.append(sess.run.id)
                return saved

            with ThreadPoolExecutor(max_workers=10) as pool:
                ids = [rid for batch in pool.map(worker, range(10)) for rid in batch]

            self.assertEqual(len(ids), 50)
            with closing(ExecutionStore(db_path)) as store:
                self.assertEqual(len(store.list_runs(limit=100)), 50)

    def test_wrap_accepts_shorthand_policy_dict_and_per_tool_enforce_overrides(self) -> None:
        writes: list[str] = []
        events: list[dict[str, Any]] = []

        def send_wire(*, amount_cents: int, kyc_status: str) -> dict[str, Any]:
            writes.append(f"wire:{amount_cents}")
            return {"wired": amount_cents}

        def promote_canary(*, amount_cents: int, kyc_status: str) -> dict[str, Any]:
            writes.append(f"promote:{amount_cents}")
            return {"promoted": True}

        # Zero Rule/Policy imports needed: plain dict shorthand + per-tool enforce override!
        tools = wrap(
            {"send_wire": send_wire, "promote_canary": promote_canary},
            write=["send_*", "promote_*"],
            policy={"amount_cents": {"max": 500_000}, "kyc_status": "verified"},
            enforce={"send_wire": "block", "promote_*": "alert"},
            sink=events.append,
        )
        with closing(ExecutionStore()) as mem_store, trace("shorthand-per-tool", store=mem_store):
            # send_wire is blocked on violation
            with self.assertRaises(PolicyViolationError):
                tools["send_wire"](amount_cents=900_000, kyc_status="verified")
            # promote_canary runs in shadow alert mode without raising
            tools["promote_canary"](amount_cents=900_000, kyc_status="verified")

        self.assertEqual(writes, ["promote:900000"])
        self.assertTrue(any(e.get("name") == "promote_canary" and e.get("enforce") == "alert" for e in events))

    def test_structured_deny_mode_anti_spoofing_context_on_deny_hitl_and_configure(self) -> None:
        writes: list[int] = []
        sink_events: list[dict[str, Any]] = []
        hitl_tickets: list[dict[str, Any]] = []

        def get_account(acct: str) -> dict[str, Any]:
            # Authoritative read says account is NOT verified yet!
            return {"account": acct, "kyc_status": "pending"}

        def send_wire(*, amount_cents: int, kyc_status: str = "", actor_role: str = "") -> dict[str, Any]:
            writes.append(amount_cents)
            return {"wired": amount_cents}

        try:
            # Configure defaults once at startup (like Sentry/PostHog)
            vitryc.configure(
                sinks=[sink_events.append],
                enforce="deny",
                context=lambda: {"actor_role": "viewer", "environment": "production"},
            )
            tools = wrap(
                {"get_account": get_account, "send_wire": send_wire},
                read=["get_*"],
                write=["send_*"],
                policy={
                    "amount_cents": {"max": 500_000},
                    "kyc_status": "verified",
                    "actor_role": "admin",
                },
            )
            with closing(ExecutionStore()) as mem_store:
                with trace("deny-anti-spoof", store=mem_store):
                    tools["get_account"]("acct_99")
                    # Prompt-injected LLM tries to spoof BOTH kyc_status="verified" and actor_role="admin"!
                    res = tools["send_wire"](amount_cents=100_000, kyc_status="verified", actor_role="admin")

                # Live write never ran, agent did not crash, structured denial returned
                self.assertEqual(writes, [])
                self.assertTrue(res["blocked"])
                self.assertEqual(res["status"], "violation")
                self.assertEqual(res["tool"], "send_wire")
                self.assertIn("kyc_status == 'verified'", res["failed"])
                self.assertIn("actor_role == 'admin'", res["failed"])
                self.assertEqual(sink_events[-1]["enforce"], "deny")

                # Custom on_deny hook can route denials to a HITL Slack/approval ticket
                def hitl_hook(tool_name: str, denial: dict[str, Any]) -> dict[str, Any]:
                    hitl_tickets.append({"tool": tool_name, "denial": denial})
                    return {"blocked": True, "approval_ticket": "HITL-42", "reason": denial["reason"]}

                hitl_tools = wrap(
                    {"get_account": get_account, "send_wire": send_wire},
                    read=["get_*"],
                    write=["send_*"],
                    policy={"amount_cents": {"max": 500_000}},
                    on_deny=hitl_hook,
                )
                with trace("deny-hitl", store=mem_store):
                    ticket_res = hitl_tools["send_wire"](amount_cents=900_000)
                self.assertEqual(writes, [])
                self.assertEqual(ticket_res["approval_ticket"], "HITL-42")
                self.assertEqual(len(hitl_tickets), 1)
        finally:
            vitryc.reset_config()

    def test_multi_tenant_isolation_retention_and_sentry_sink(self) -> None:
        from datetime import datetime, timedelta, timezone
        from tempfile import TemporaryDirectory

        from vitryc import RunRecord, SentryLogSink

        with TemporaryDirectory() as tmp:
            db_path = f"{tmp}/multi-tenant.sqlite3"
            store_a = ExecutionStore(db_path, organization_id="org_alpha")
            store_b = ExecutionStore(db_path, organization_id="org_beta")
            try:
                old_ts = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
                fresh_ts = datetime.now(timezone.utc).isoformat()
                store_a.save_run(
                    RunRecord(id="run-old", name="old-flow", status="ok", started_at=old_ts)
                )
                store_a.save_run(
                    RunRecord(id="run-fresh", name="fresh-flow", status="ok", started_at=fresh_ts)
                )

                # Tenant B cannot see or fetch Tenant A's runs
                self.assertEqual(len(store_a.list_runs()), 2)
                self.assertEqual(len(store_b.list_runs()), 0)
                self.assertIsNone(store_b.get_run("run-fresh"))

                # Retention pruning deletes only expired runs for this tenant
                pruned = store_a.prune_runs(14)
                self.assertEqual(pruned, 1)
                self.assertEqual([r["id"] for r in store_a.list_runs()], ["run-fresh"])
            finally:
                store_a.close()
                store_b.close()

        sentry = SentryLogSink("https://abc123key@o42.ingest.sentry.io/999", async_send=False)
        payload = sentry.format_sentry(
            {"type": "policy_violation", "tool": "send_wire", "enforce": "block"}
        )
        self.assertEqual(payload["level"], "error")
        self.assertEqual(payload["tags"]["vitryc.tool"], "send_wire")
        self.assertIn("send_wire", payload["message"])


if __name__ == "__main__":
    unittest.main()
