"""Loopback transport for the Neural Lab canvas: one page, one experiment at a time."""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socketserver
import sys
from threading import Lock, Thread
from typing import Any

from vitryc.adapters import document
from .canvas import execute

LIMIT = 2 * 1024 * 1024
RECENT = 20
CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data: blob:; font-src data:; connect-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


class Refused(Exception):
    """An HTTP status and a message that is safe to show the client."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


class Jobs:
    """Runs one job at a time and remembers the most recent states in memory."""

    def __init__(self, output: Path, pins: dict[str, Path]) -> None:
        self.output, self.pins = output, pins
        self.lock = Lock()
        self.states: dict[str, dict[str, Any]] = {}

    def start(self, graph: dict[str, Any]) -> str:
        with self.lock:
            if any(state["state"] == "running" for state in self.states.values()):
                raise Refused(409, "An experiment is already running")
            key = secrets.token_hex(16)
            directory = self.output / key
            try:
                directory.mkdir(mode=0o700)
            except OSError:
                raise Refused(500, "Cannot create the run directory") from None
            self.states[key] = {"id": key, "state": "running", "progress": "Starting"}
            while len(self.states) > RECENT:
                del self.states[next(iter(self.states))]
        Thread(target=self._run, args=(key, graph, directory), daemon=True).start()
        return key

    def get(self, key: str) -> dict[str, Any] | None:
        with self.lock:
            state = self.states.get(key)
            return dict(state) if state else None

    def _update(self, key: str, **changes: Any) -> None:
        with self.lock:
            if self.states[key]["state"] == "running":
                self.states[key].update(changes)

    def _run(self, key: str, graph: dict[str, Any], directory: Path) -> None:
        try:
            result = execute(
                graph,
                directory,
                dict(self.pins),
                lambda message: self._update(key, progress=str(message)[:500]),
            )
            if not isinstance(result, dict):
                raise TypeError("result must be an object")
            # Snapshot now, so an unserializable result fails the job and not every later poll.
            result = json.loads(json.dumps(result, allow_nan=False))
        except BaseException as error:  # Even SystemExit must not leave the job "running".
            # Only plain ValueError carries validation text; subclasses can quote their input.
            safe = str(error)[:500] if type(error) is ValueError else ""
            self._update(key, state="failed", error=safe or "Experiment failed")
        else:
            self._update(key, state="completed", result=result)


class Server(ThreadingHTTPServer):
    def __init__(self, page: Path, output: Path, pins: dict[str, Path], port: int = 0) -> None:
        self.page = page.read_bytes()
        output.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.jobs = Jobs(output, dict(pins))
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def server_bind(self) -> None:
        # HTTPServer does a reverse DNS lookup here, which can stall for seconds on macOS.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request: Any, client_address: Any) -> None:
        print(f"Request failed: {type(sys.exc_info()[1]).__name__}", file=sys.stderr)


class Handler(BaseHTTPRequestHandler):
    server: Server
    server_version = "Vitryc"
    sys_version = ""
    timeout = 15

    def log_message(self, *args: Any) -> None:
        """Keep request targets and payloads out of logs."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        # The base class calls this for malformed requests and unsupported methods.
        self._json(code, {"error": HTTPStatus(code).phrase})

    def _send(self, status: int, body: bytes, mime: str) -> None:
        self.send_response(status)
        for name, value in (
            ("Content-Type", mime + "; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Content-Security-Policy", CSP),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Cross-Origin-Resource-Policy", "same-origin"),
            ("Cache-Control", "no-store"),
        ):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, value: dict[str, Any]) -> None:
        self._send(status, json.dumps(value).encode(), "application/json")

    def _guard(self) -> None:
        if self.headers.get_all("Host") != [self.server.host]:
            raise Refused(403, "Unexpected host")
        if self.headers.get_all("Origin", []) not in ([], ["http://" + self.server.host]):
            raise Refused(403, "Cross-origin request refused")
        if self.path.startswith("/api/"):
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                raise Refused(403, "Cross-origin request refused")
            # A custom header forces a CORS preflight, which this server never grants.
            if self.headers.get_all("X-Vitryc") != ["canvas"]:
                raise Refused(403, "Missing X-Vitryc header")

    def _body(self) -> bytes:
        lengths = self.headers.get_all("Content-Length", [])
        if "Transfer-Encoding" in self.headers or len(lengths) != 1:
            raise Refused(411, "One Content-Length is required")
        if not (lengths[0].isascii() and lengths[0].isdigit() and len(lengths[0]) < 16):
            raise Refused(400, "Invalid Content-Length")
        length = int(lengths[0])
        if length > LIMIT:
            # Drain a moderate overrun so the client can read the answer before the close.
            left = min(length, 4 * LIMIT)
            while left > 0 and (chunk := self.rfile.read(min(left, 65536))):
                left -= len(chunk)
            raise Refused(413, "Graph is larger than 2 MiB")
        body = self.rfile.read(length)
        if len(body) != length:
            raise Refused(400, "Incomplete body")
        return body

    def _get(self) -> None:
        self._guard()
        if self.path == "/":
            return self._send(200, self.server.page, "text/html")
        if self.path == "/api/info":
            return self._json(200, {"pins": sorted(self.server.jobs.pins)})
        prefix = "/api/runs/"
        state = self.path.startswith(prefix) and self.server.jobs.get(self.path[len(prefix) :])
        if not state:
            raise Refused(404, "Not found")
        self._json(200, state)

    def _post(self) -> None:
        body = self._body()  # Read first: closing on unread data can reset the connection.
        self._guard()
        if self.path != "/api/runs":
            raise Refused(404, "Not found")
        try:
            graph = document(body.decode("utf-8"))
            json.dumps(graph, allow_nan=False)  # The parser accepts NaN and 1e999.
        except (ValueError, RecursionError):
            raise Refused(400, "Invalid JSON") from None
        if not isinstance(graph, dict):
            raise Refused(400, "Graph must be a JSON object")
        self._json(202, {"id": self.server.jobs.start(graph)})

    def do_GET(self) -> None:
        try:
            self._get()
        except Refused as error:
            self._json(error.status, {"error": error.message})

    def do_POST(self) -> None:
        try:
            self._post()
        except Refused as error:
            self._json(error.status, {"error": error.message})


def serve(page: Path, output: Path, pins: dict[str, Path], port: int = 0) -> None:
    """Serve the canvas on 127.0.0.1 until interrupted; port 0 picks a free port."""
    with Server(page, output, pins, port) as server:
        print(f"Vitryc Neural Lab: http://{server.host}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
