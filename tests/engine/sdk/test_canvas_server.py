"""Transport checks for the canvas server; the experiment runner is mocked."""

from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from socket import socketpair
from threading import Event
import time
from unittest import TestCase
from unittest.mock import patch

from lab.neural import server as canvas

API = {"X-Vitryc": "canvas"}


class CanvasServer(TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "Neural.html").write_bytes(b"<p>canvas</p>")
        self.output = root / "runs"
        self.server = canvas.Server(
            root / "Neural.html", self.output, {"q25": root / "secret", "mini": root / "secret"}
        )
        self.addCleanup(self.server.server_close)

    def call(self, method, path, body=None, headers=API):
        # A socket pair carries real HTTP even where a sandbox refuses loopback connections.
        near, far = socketpair()
        near.settimeout(5)
        connection = HTTPConnection("127.0.0.1", self.server.server_port)
        connection.sock = near
        try:
            self.server.process_request(far, ("127.0.0.1", 0))
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            self.headers = response.headers
            return response.status, response.read()
        finally:
            connection.close()

    def api(self, *args, **kwargs):
        status, body = self.call(*args, **kwargs)
        value = json.loads(body)
        if status >= 300:
            self.assertEqual(list(value), ["error"])
        return status, value

    def finish(self, key):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status, state = self.api("GET", "/api/runs/" + key)
            self.assertEqual(status, 200)
            if state["state"] != "running":
                return state
            time.sleep(0.01)
        self.fail("job did not finish")

    def run_with(self, execute):
        with patch.object(canvas, "execute", execute):
            status, value = self.api("POST", "/api/runs", "{}")
            self.assertEqual(status, 202)
            return self.finish(value["id"])

    def test_page_and_info(self) -> None:
        status, body = self.call("GET", "/", headers={})
        self.assertEqual((status, body), (200, b"<p>canvas</p>"))
        self.assertIn("connect-src 'self'", self.headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", self.headers)
        self.assertNotIn("Set-Cookie", self.headers)
        self.assertEqual(self.api("GET", "/api/info"), (200, {"pins": ["mini", "q25"]}))

    def test_origin_controls(self) -> None:
        host = self.server.host
        self.assertEqual(self.api("GET", "/api/info", headers={})[0], 403)
        for extra in (
            {"Host": "localhost:" + host.split(":")[1]},
            {"Host": "evil.example"},
            {"Origin": "http://evil.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(extra):
                self.assertEqual(self.api("GET", "/api/info", headers={**API, **extra})[0], 403)
                self.assertEqual(
                    self.api("POST", "/api/runs", "{}", headers={**API, **extra})[0], 403
                )
        same = {**API, "Origin": "http://" + host}
        self.assertEqual(self.api("GET", "/api/info", headers=same)[0], 200)
        self.assertEqual(self.api("OPTIONS", "/api/runs")[0], 501)
        self.assertNotIn("Access-Control-Allow-Origin", self.headers)

    def test_bad_requests_never_execute(self) -> None:
        with patch.object(canvas, "execute") as execute:
            for body in ("", "{", "[]", '{"a":1,"a":2}', '{"a":NaN}', '{"a":1e999}', b"\xff"):
                with self.subTest(body):
                    self.assertEqual(self.api("POST", "/api/runs", body)[0], 400)
            self.assertEqual(self.api("POST", "/api/runs", b" " * (canvas.LIMIT + 1))[0], 413)
            chunked = {**API, "Transfer-Encoding": "chunked"}
            self.assertEqual(self.api("POST", "/api/runs", headers=chunked)[0], 411)
            self.assertEqual(self.api("POST", "/api/other", "{}")[0], 404)
            for path in ("/api/runs/unknown", "/api/runs/../../x", "/Neural.html"):
                self.assertEqual(self.api("GET", path)[0], 404)
        execute.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_one_job_with_progress(self) -> None:
        entered, release, seen = Event(), Event(), []

        def execute(graph, directory, pins, progress):
            seen.append((graph, directory, sorted(pins), directory.stat().st_mode & 0o777))
            progress("Layer 3")
            entered.set()
            release.wait(5)
            return {"summary": 1}

        self.addCleanup(release.set)
        with patch.object(canvas, "execute", execute):
            status, value = self.api("POST", "/api/runs", '{"nodes":[]}')
            self.assertEqual((status, list(value)), (202, ["id"]))
            key = value["id"]
            self.assertTrue(entered.wait(5))
            self.assertEqual(
                self.api("GET", "/api/runs/" + key)[1],
                {"id": key, "state": "running", "progress": "Layer 3"},
            )
            self.assertEqual(self.api("POST", "/api/runs", "{}")[0], 409)
            release.set()
            state = self.finish(key)
        self.assertEqual((state["state"], state["result"]), ("completed", {"summary": 1}))
        self.assertEqual(seen, [({"nodes": []}, self.output / key, ["mini", "q25"], 0o700)])

    def test_failures_are_safe_and_release_the_slot(self) -> None:
        def failing(error):
            def execute(*args):
                raise error

            return execute

        for error, message in (
            (ValueError("Unknown node type"), "Unknown node type"),
            (OSError("/home/private/model"), "Experiment failed"),
            (UnicodeDecodeError("utf-8", b"secret", 0, 1, "bad"), "Experiment failed"),
            (SystemExit(1), "Experiment failed"),
        ):
            with self.subTest(type(error).__name__):
                state = self.run_with(failing(error))
                self.assertEqual((state["state"], state["error"]), ("failed", message))
        self.assertEqual(self.run_with(lambda *args: {"a": object()})["state"], "failed")
        self.assertEqual(self.run_with(lambda *args: {})["state"], "completed")

    def test_recent_states_are_bounded(self) -> None:
        with patch.object(canvas, "RECENT", 2):
            first = self.run_with(lambda *args: {})["id"]
            self.run_with(lambda *args: {})
            self.run_with(lambda *args: {})
        self.assertEqual(self.api("GET", "/api/runs/" + first)[0], 404)
        self.assertEqual(len(self.server.jobs.states), 2)
