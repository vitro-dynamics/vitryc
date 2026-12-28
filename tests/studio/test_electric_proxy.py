"""Tests for pure-Python Studio analytics and authenticated Electric Shape proxy."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from unittest import TestCase
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from src.studio.api.analytics import report
from src.studio.api.electric_proxy import proxy_shape


class StudioFoundationTests(TestCase):
    def test_pure_python_analytics_report_matches_contract(self) -> None:
        snapshot = {
            "revision": 7,
            "items": [
                {"kind": "playback", "status": "violation", "disposition": "escalate", "source": "refund-dispute"},
                {"kind": "playback", "status": "clear", "disposition": "resolved", "source": "refund-dispute"},
                {"kind": "capture", "status": "error", "disposition": "open", "source": "langgraph"},
            ],
        }
        out = report(snapshot)
        self.assertEqual(out["format"], "vitryc-project-1")
        self.assertEqual(out["revision"], 7)
        self.assertEqual(out["total"], 3)
        self.assertEqual(out["kind"], {"capture": 1, "playback": 2})
        self.assertEqual(out["status"], {"clear": 1, "error": 1, "violation": 1})
        self.assertEqual(len(out["review_queue"]), 2)
        self.assertNotIn("resolved", [row["disposition"] for row in out["review_queue"]])

    def test_electric_shape_proxy_enforces_allowlist_and_project_scope(self) -> None:
        seen_requests: list[dict[str, list[str]]] = []

        class FakeElectric(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                parts = urlsplit(self.path)
                seen_requests.append(parse_qs(parts.query))
                body = json.dumps([{"headers": {"control": "up-to-date"}}]).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("electric-handle", "handle-42")
                self.send_header("electric-offset", "0_0")
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeElectric)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            project_id = str(uuid4())
            origin = f"http://127.0.0.1:{server.server_port}"

            # Disallowed table must fail closed before any network call
            with self.assertRaises(ValueError):
                proxy_shape("principals", project_id, {}, base_url=origin)
            self.assertEqual(seen_requests, [])

            # Client-supplied where/table overrides must be ignored in favor of server scope
            status, body, headers = proxy_shape(
                "runs",
                project_id,
                {"offset": "-1", "where": "1=1", "table": "studio_private.principals", "live": "true"},
                base_url=origin,
                secret="dev-secret",
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("electric-handle"), "handle-42")
            self.assertEqual(json.loads(body), [{"headers": {"control": "up-to-date"}}])

            params = seen_requests[0]
            self.assertEqual(params["table"], ["vitryc_sync.runs"])
            self.assertEqual(params["where"], ["project_id = $1"])
            self.assertEqual(params["params[1]"], [project_id])
            self.assertEqual(params["live"], ["true"])
            self.assertEqual(params["secret"], ["dev-secret"])
        finally:
            server.shutdown()
            server.server_close()
