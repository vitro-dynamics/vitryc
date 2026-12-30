"""Tests for full-payload agent execution capture, Fork & Replay, side-effect guards, and Durable Streams."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest import TestCase

import vitryc
from vitryc.execution import (
    ExecutionStore,
    RunRecord,
    SpanRecord,
    compare_runs,
    fork_run,
    tool,
    trace,
)
from vitryc.streams import DurableStreamClient


class ExecutionAndForkTests(TestCase):
    def test_full_payload_capture_and_sqlite_persistence(self) -> None:
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "traces.sqlite3"
            store = vitryc.start(db_path)
            self.assertEqual(store.schema_version(), 2)

            @tool(kind="tool", effect="read")
            def fetch_order(order_id: str) -> dict:
                return {"order_id": order_id, "amount_cents": 4200, "state": "confirmed"}

            @tool(kind="model", effect="read")
            def decide(context: dict, model: str = "model-a") -> dict:
                return {
                    "decision": "approved" if context["amount_cents"] <= 5000 else "rejected",
                    "usage": {"input_tokens": 1200, "output_tokens": 45},
                }

            with trace("refund-investigation", store=store) as session:
                order = fetch_order("S17")
                reply = decide(context=order, model="model-a")
                session.set_decision(reply["decision"])
                session.attach_evidence("clear", {"contract": "payment-review-v1"})

            reopened = ExecutionStore(db_path)
            loaded = reopened.get_run(session.run.id)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.status, "ok")
            self.assertEqual(loaded.decision, "approved")
            self.assertEqual(loaded.input_tokens, 1200)
            self.assertEqual(loaded.output_tokens, 45)
            self.assertEqual(loaded.evidence_status, "clear")
            self.assertEqual(len(loaded.spans), 2)
            self.assertEqual(loaded.spans[0].output["order_id"], "S17")
            self.assertEqual(loaded.spans[1].model, "model-a")

    def test_fork_replays_upstream_cassette_and_compares_outcomes(self) -> None:
        store = ExecutionStore(":memory:")
        db_calls = 0

        @tool(kind="tool", effect="read")
        def db_lookup(order_id: str) -> dict:
            nonlocal db_calls
            db_calls += 1
            return {"order_id": order_id, "paid_cents": 4200}

        @tool(kind="retrieval", effect="read")
        def retrieve_policy(topic: str) -> dict:
            return {"policy": "reject all refunds above 2000 cents"}

        @tool(kind="model", effect="read")
        def model_decide(context: dict, model: str = "model-a") -> dict:
            allow = "5000" in context["policy"]
            return {
                "decision": "approved" if allow else "rejected",
                "usage": {
                    "input_tokens": 3810 if allow else 4280,
                    "output_tokens": 30,
                },
            }

        def run_agent() -> str:
            order = db_lookup("S17")
            doc = retrieve_policy("refunds")
            out = model_decide(context={**order, **doc}, model="model-a")
            session = vitryc.current_session()
            assert session is not None
            session.attach_evidence(
                "clear" if out["decision"] == "approved" else "violation",
                {"decision": out["decision"]},
            )
            return out["decision"]

        with trace("refund-agent", store=store) as orig:
            orig.set_decision(run_agent())

        self.assertEqual(db_calls, 1)
        self.assertEqual(orig.run.decision, "rejected")
        self.assertEqual(orig.run.evidence_status, "violation")

        # Fork from step 1 (retrieve_policy): step 0 (db_lookup) MUST be replayed from cassette
        forked = fork_run(
            store,
            orig.run.id,
            from_span="retrieve_policy",
            agent_fn=run_agent,
            unsafe_in_process=True,
            overrides={
                "retrieve_policy": {"output": {"policy": "approve refunds up to 5000 cents"}}
            },
        )

        # db_lookup was NOT called a second time!
        self.assertEqual(db_calls, 1)
        self.assertEqual(forked.parent_run_id, orig.run.id)
        self.assertEqual(forked.decision, "approved")
        self.assertEqual(forked.evidence_status, "clear")
        self.assertEqual(forked.spans[0].status, "replayed")
        self.assertEqual(forked.spans[0].replayed_from_span_id, orig.run.spans[0].id)
        self.assertTrue(forked.spans[1].overridden)

        diff = compare_runs(orig.run, forked)
        self.assertEqual(diff["replayed_steps"], 1)
        self.assertGreaterEqual(diff["diverged_steps"], 2)
        self.assertEqual(diff["summary"]["decision"], {"original": "rejected", "experiment": "approved"})
        self.assertEqual(diff["summary"]["evidence"], {"original": "violation", "experiment": "clear"})
        self.assertEqual(diff["summary"]["input_tokens"]["delta"], -470)

    def test_comparison_counts_insertions_and_removals_without_phantom_calls(self) -> None:
        def run(key: str, seq: int) -> RunRecord:
            call = SpanRecord(id=f"call-{key}", run_id=key, seq=seq, name="lookup", kind="tool")
            return RunRecord(id=key, name="agent", status="ok", started_at="2026-01-01T00:00:00Z", spans=[call])

        before, after = run("a", 1), run("b", 3)
        diff = compare_runs(before, after)
        self.assertEqual(diff["diverged_steps"], 2)
        self.assertEqual([s["seq"] for s in diff["steps"]], [1, 3])
        self.assertIsNone(diff["steps"][0]["experiment_status"])
        self.assertIsNone(diff["steps"][1]["original_status"])

    def test_fork_blocks_write_side_effects_by_default(self) -> None:
        store = ExecutionStore(":memory:")
        charges_executed = 0

        @tool(kind="tool", effect="read")
        def check_balance() -> dict:
            return {"balance": 10000}

        @tool(kind="tool", effect="write")
        def issue_refund(amount_cents: int) -> dict:
            nonlocal charges_executed
            charges_executed += 1
            return {"refund_id": "rf_1", "amount_cents": amount_cents}

        def agent() -> dict:
            bal = check_balance()
            return issue_refund(4200 if bal["balance"] >= 4200 else 0)

        with trace("payout-agent", store=store) as orig:
            orig.set_decision(agent())
        self.assertEqual(charges_executed, 1)

        # Forking at issue_refund blocks the live write by default
        blocked = fork_run(
            store,
            orig.run.id,
            from_span="issue_refund",
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={"issue_refund": {"kwargs": {"amount_cents": 2400}}},
        )
        self.assertEqual(charges_executed, 1)
        self.assertEqual(blocked.status, "blocked")
        self.assertEqual(blocked.spans[1].status, "blocked")

        # Supplying a mock output override succeeds safely without touching live side effects
        mocked = fork_run(
            store,
            orig.run.id,
            from_span="issue_refund",
            agent_fn=agent,
            unsafe_in_process=True,
            overrides={"issue_refund": {"output": {"refund_id": "mock_rf", "amount_cents": 2400}}},
        )
        self.assertEqual(charges_executed, 1)
        self.assertEqual(mocked.status, "ok")
        self.assertEqual(mocked.decision["refund_id"], "mock_rf")

        # Explicit opt-in allows executing the write tool
        allowed = fork_run(
            store,
            orig.run.id,
            from_span="issue_refund",
            agent_fn=agent,
            unsafe_in_process=True,
            allow_side_effects=True,
        )
        self.assertEqual(charges_executed, 2)
        self.assertEqual(allowed.status, "ok")

    def test_redaction_hook_applies_to_stored_payloads(self) -> None:
        store = ExecutionStore(":memory:")

        def redact(obj):
            if isinstance(obj, dict):
                return {k: ("[REDACTED]" if k == "secret" else redact(v)) for k, v in obj.items()}
            if isinstance(obj, list):
                return [redact(v) for v in obj]
            return obj

        @tool(kind="tool", effect="read")
        def fetch(secret: str) -> dict:
            return {"ok": True, "secret": secret}

        with trace("redacted-run", store=store, redact=redact) as session:
            result = fetch(secret="sk-live-123")
            # Caller still gets live unredacted value in Python; stored span is redacted
            self.assertEqual(result["secret"], "sk-live-123")

        saved = store.get_run(session.run.id)
        assert saved is not None
        self.assertEqual(saved.spans[0].input["kwargs"]["secret"], "[REDACTED]")
        self.assertEqual(saved.spans[0].output["secret"], "[REDACTED]")

    def test_durable_streams_http_round_trip(self) -> None:
        streams: dict[str, list[dict]] = {}

        class StreamHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_PUT(self):
                streams.setdefault(self.path, [])
                self.send_response(201)
                self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                event = json.loads(self.rfile.read(length).decode("utf-8"))
                bucket = streams.setdefault(self.path, [])
                bucket.append(event)
                self.send_response(200)
                self.send_header("Stream-Next-Offset", str(len(bucket)))
                self.end_headers()

            def do_GET(self):
                path, _, query = self.path.partition("?")
                offset = 0
                if "offset=" in query:
                    raw = query.split("offset=", 1)[1].split("&", 1)[0]
                    offset = 0 if raw == "-1" else int(raw)
                bucket = streams.get(path, [])
                body = json.dumps(bucket[offset:]).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Stream-Next-Offset", str(len(bucket)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = DurableStreamClient(f"http://127.0.0.1:{server.server_port}")
            store = ExecutionStore(":memory:")

            @tool(kind="tool", effect="read")
            def ping(x: int) -> int:
                return x + 1

            with trace("streamed-run", store=store, on_event=client.publisher("run-1", fail_open=False)):
                ping(41)

            events, next_offset = client.read("run-1", offset="-1")
            self.assertEqual([e["type"] for e in events], ["run.started", "span.completed", "run.finished"])
            self.assertEqual(next_offset, "3")

            tail, _ = client.read("run-1", offset="2")
            self.assertEqual(len(tail), 1)
            self.assertEqual(tail[0]["type"], "run.finished")
        finally:
            server.shutdown()
            server.server_close()
