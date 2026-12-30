"""Tests for 1-line vitryc.wrap() drop-in overrides and external log sink connectors/importers."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from typing import Any
import unittest

import vitryc
from vitryc import (
    DatadogLogSink,
    ExecutionStore,
    JsonlSink,
    LangfuseSink,
    OtlpLogSink,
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


if __name__ == "__main__":
    unittest.main()
