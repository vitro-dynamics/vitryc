"""Private, single-origin Studio. No static directory traversal or exported database handles."""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import psycopg

from vitryc.adapters import document
from vitryc.capture import validate
from vitryc.playback import MAX_BYTES, MAX_RECEIPT

from . import graphql_api
from .analytics import report
from .evidence import playback, template
from .notify import revision
from .store import Conflict, Forbidden, NotFound, Store, Unauthorized

Json = dict[str, Any]
ROUTE = re.compile(
    r"/api/projects/([0-9a-f-]{36})/(graphql|overview|template|members|activity|revision|report|captures|playbacks|cases/([0-9a-f-]{36})(/reviews)?)"
)
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".md": "text/plain; charset=utf-8",
}
GUIDES = (
    "Hosted-126",
    "Shadow-126",
    "Builder-126",
    "Neural-126",
    "Studio-125",
    "Prose-128",
    "Electric",
)


def static_files(web: Path, tools: Path) -> dict[str, Path]:
    mapping = {"/": web / "index.html", "/app.css": web / "app.css", "/app.js": web / "app.js"}
    for font in ("geist", "geist-mono", "doto"):
        mapping[f"/{font}.woff2"] = web.parent / "fonts" / f"{font}.woff2"
    if not tools.is_dir():
        return mapping
    for name in ("Studio", "Builder", "Neural", "Pilot"):
        mapping[f"/tools/{name}.html"] = tools / f"{name}.html"
    for name in GUIDES:
        mapping[f"/tools/{name}.md"] = tools / f"{name}.md"
    return mapping


def access(store: Store, token: str, project: str, roles: set[str]) -> str:
    for membership in store.me(token)["projects"]:
        if membership["id"] == project and membership["role"] in roles:
            return membership["role"]
    raise Forbidden


def read(
    store: Store,
    token: str,
    project: str,
    action: str,
    case_id: str | None,
    client: httpx.Client | None,
) -> Json:
    if case_id is not None:
        return store.detail(token, project, case_id)
    if action == "members":
        return store.members(token, project)
    if action == "overview":
        return store.overview(token, project)
    if action == "activity":
        return store.activity(token, project)
    if action == "template":
        access(store, token, project, {"owner", "reviewer", "viewer"})
        return template(store.settings.starters[0])
    if action == "revision":
        return revision(store, token, project, client)
    if action == "report":
        data = report(store.overview(token, project))
        access(store, token, project, {"owner", "reviewer", "viewer"})
        return data
    raise NotFound


def write(
    store: Store, token: str, project: str, action: str, case_id: str | None, body: Json
) -> Json:
    if case_id is not None:
        return store.append(token, project, case_id, body)
    if action == "members":
        return store.manage(token, project, body)
    if action == "captures":
        validate(body)
        return store.ingest(token, project, title=body["run"], source=body["source"], payload=body)
    if action == "playbacks":
        value = playback(body, store.settings)
        return store.ingest(
            token, project, title=value["run"], source=body["starter"], payload=value
        )
    raise NotFound


class Server(ThreadingHTTPServer):
    # Drain in-flight requests before closing the database or Electric client.
    daemon_threads = False

    def __init__(
        self,
        store: Store,
        assets: dict[str, Path],
        port: int = 0,
        client: httpx.Client | None = None,
    ) -> None:
        self.store = store
        self.assets = assets
        self.client = client
        super().__init__(("127.0.0.1", port), Handler)
        self.host = "127.0.0.1" if self.server_port == 80 else f"127.0.0.1:{self.server_port}"
        self.url = "http://" + self.host


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 10

    def log_message(self, format: str, *args: object) -> None:
        pass  # No private request targets, exception strings, credentials or payloads.

    def reply(self, code: int, data: bytes, mime: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        inline = self.path.startswith("/tools/")
        script = "'unsafe-inline'" if inline else "'self'"
        connect = "'none'" if inline else "'self'"
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'none'; script-src {script}; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; connect-src {connect}; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def error(self, status: int, reason: str) -> None:
        self.reply(status, json.dumps({"error": reason}).encode())

    def token(self) -> str:
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not auth[0].startswith("Bearer ") or len(auth[0]) > 512:
            raise Unauthorized
        return auth[0][7:]

    def body(self, limit: int) -> Json:
        sizes = self.headers.get_all("Content-Length", [])
        if (
            "Transfer-Encoding" in self.headers
            or len(sizes) != 1
            or not re.fullmatch("[1-9][0-9]{0,7}", sizes[0])
            or len(self.headers.get_all("Content-Type", [])) != 1
            or self.headers.get_content_type() != "application/json"
        ):
            raise ValueError
        n = int(sizes[0])
        if n > limit:
            raise OverflowError
        raw = self.rfile.read(n)
        if len(raw) != n:
            raise ValueError
        obj = document(raw.decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError
        return obj

    def api(self) -> Json:
        store = self.server.store
        token = self.token()
        if self.path == "/api/me" and self.command == "GET":
            return {**store.me(token), "settings": store.settings.public()}
        m = ROUTE.fullmatch(self.path)
        if not m:
            raise NotFound
        project, action, case, review = m.groups()
        if str(UUID(project)) != project or (case and str(UUID(case)) != case):
            raise NotFound
        post = (
            action in ("playbacks", "captures", "graphql")
            or bool(review)
            or (action == "members" and self.command == "POST")
        )
        if post != (self.command == "POST"):
            raise NotFound
        if not post:
            return read(store, token, project, action, case, self.server.client)
        if action == "graphql":
            role = access(store, token, project, {"owner", "writer", "reviewer", "viewer"})
            return graphql_api.execute(
                self.body(graphql_api.MAX_BODY),
                role,
                {
                    "overview": lambda info: store.overview(token, project),
                    "case": lambda info, id: store.detail(token, project, id),
                    "submitPlayback": lambda info, requestJson: write(
                        store, token, project, "playbacks", None, document(requestJson)
                    ),
                    "submitCapture": lambda info, input: write(
                        store, token, project, "captures", None, input
                    ),
                },
            )
        roles = {"owner"}
        if review:
            roles.add("reviewer")
        elif action == "captures":
            roles.add("writer")
        access(store, token, project, roles)
        return write(
            store, token, project, action, case, self.body(MAX_RECEIPT if review else MAX_BYTES)
        )

    def dispatch(self) -> None:
        if self.headers.get_all("Host") != [self.server.host] or self.headers.get_all(
            "Origin", []
        ) not in ([], [self.server.url]):
            return self.error(403, "Use the exact local Studio address")
        if self.command == "GET" and self.path in self.server.assets:
            asset = self.server.assets[self.path]
            try:
                data = asset.read_bytes()
            except OSError:
                return self.error(503, "Build the interface before starting Studio")
            return self.reply(200, data, TYPES[asset.suffix])
        self.respond_api()

    def respond_api(self) -> None:
        try:
            result = self.api()
            data = json.dumps(
                result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()
        except Unauthorized:
            return self.error(401, "Sign in again")
        except Forbidden:
            return self.error(403, "Project access denied")
        except NotFound:
            return self.error(404, "Not found in this project")
        except Conflict:
            return self.error(409, "Record or revision conflict. Refresh before resubmitting.")
        except OverflowError:
            return self.error(413, "Request exceeds the limit")
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            return self.error(400, "Invalid input. Check the schema, scope and evidence.")
        except (psycopg.Error, RuntimeError, OSError):
            return self.error(
                503, "Storage unavailable; retry the same submission after checking history"
            )
        self.reply(200, data)

    do_GET = do_POST = dispatch
