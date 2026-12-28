"""Disposable loopback Studio review host. See docs/Hosted-126.md."""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from uuid import UUID, uuid4, uuid5

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from vitryc import VersionConflict
from vitryc.playback import MAX_RECEIPT

from .check import cluster, install
from .check_reviews import example_packet
from .reviews import ReviewStream
from .shape import review_versions

_PIN = "7f12812a054313f49f2cbed74be26a9b75c7ccffb0efb2d456a76e18da1c2152"
_MEMBERS = {"alice": "refund", "ben": "refund", "cleo": "control"}
_ROUTE = re.compile(r"/projects/(refund|control)/(packet|history|versions|reviews)")


@dataclass(frozen=True)
class Scope:
    project: UUID = field(default_factory=uuid4)
    stream: UUID = field(default_factory=uuid4)


class Studio:
    """Two independent projects demonstrating the same synthetic packet."""

    def __init__(self, owner: str, electric: httpx.Client | None = None) -> None:
        self.electric = electric
        self.projects = {key: Scope() for key in set(_MEMBERS.values())}
        self.tokens = {name: secrets.token_urlsafe(32) for name in _MEMBERS}
        self._writers = {name: make_conninfo(owner, user=name) for name in _MEMBERS}
        with psycopg.connect(owner) as db:
            db.execute(Path(__file__).with_suffix(".sql").read_text())
            for reviewer, key in _MEMBERS.items():
                db.execute(
                    "INSERT INTO vitryc_private.members VALUES (%s, %s)",
                    (self.projects[key].project, reviewer),
                )

    def authenticate(self, auth: str) -> str | None:
        for name, token in self.tokens.items():
            if secrets.compare_digest(auth.encode(), f"Bearer {token}".encode()):
                return name
        return None

    def authorize(self, reviewer: str, scope: Scope) -> str:
        dsn = self._writers[reviewer]
        with psycopg.connect(dsn) as db:
            if not db.execute(
                "SELECT 1 FROM vitryc_private.members WHERE project_id=%s AND reviewer=current_user",
                (scope.project,),
            ).fetchone():
                raise PermissionError
        return dsn

    def request(
        self, reviewer: str, key: str, action: str, headers: dict[str, str], body: bytes
    ) -> bytes:
        scope = self.projects[key]
        dsn = self.authorize(reviewer, scope)
        if action == "versions":
            if self.electric is None:
                return b'{"versions":null}'
            try:
                versions = review_versions(self.electric, scope.project, scope.stream)
            except (ValueError, TypeError, httpx.HTTPError) as exc:
                raise RuntimeError("Notification unavailable") from exc
            self.authorize(reviewer, scope)  # The shape fetch may have blocked across revocation.
            return json.dumps({"versions": versions}).encode()

        # Regenerate from the trusted fixture, not an uploaded trace or browser pin.
        store = ReviewStream(dsn, scope.project, scope.stream, example_packet(), _PIN)
        if action == "packet":
            self.authorize(reviewer, scope)
            return store.packet.data
        if action == "history":
            history = self.history(store, reviewer)
            self.authorize(reviewer, scope)
            return history
        expected = headers["X-Expected-Version"]
        if not re.fullmatch(r"0|[1-9][0-9]{0,2}", expected):
            raise ValueError
        # Scope retry identity to the authenticated actor. A different reviewer
        # reusing a key cannot claim the first writer's successful submission.
        submission = uuid5(UUID(headers["X-Submission"]), reviewer)
        entry = store.append(body, submission=submission, expected_version=int(expected))
        return json.dumps({"version": entry.version, "reviewer": reviewer}).encode()

    def history(self, store: ReviewStream, reviewer: str) -> bytes:
        with psycopg.connect(store.dsn) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            entries = store._read(db)  # Verify receipts and attach authors from the same snapshot.
            authors = db.execute(
                """SELECT reviewer FROM vitryc_private.reviews
                WHERE project_id=%s AND stream_id=%s ORDER BY version""",
                (store.project, store.stream),
            )
            rows = [
                {"version": entry.version, "reviewer": author, "review": entry.review}
                for entry, (author,) in zip(entries, authors, strict=True)
            ]
        return json.dumps({"reviewer": reviewer, "pin": store.pin, "entries": rows}).encode()


def revoke(owner: str, reviewer: str) -> None:
    with psycopg.connect(owner) as db:
        db.execute("DELETE FROM vitryc_private.members WHERE reviewer=%s", (reviewer,))


class Server(ThreadingHTTPServer):
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}"


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 8

    def log_message(self, format: str, *args: object) -> None:
        pass  # Never log request targets, headers, notes or upstream URLs.

    def reply(self, code: int, data: bytes = b"{}", mime: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def handle_api(self) -> None:
        if self.headers.get_all("Host") != [self.server.host] or self.headers.get_all(
            "Origin", []
        ) not in ([], [self.server.url]):
            return self.reply(403)
        if self.command == "GET" and self.path in ("/", "/hosted.js"):
            html = self.path == "/"
            asset = Path(__file__).with_suffix(".html" if html else ".js")
            return self.reply(
                200, asset.read_bytes(), "text/html; charset=utf-8" if html else "text/javascript"
            )
        match = _ROUTE.fullmatch(self.path)
        if not match or (self.command == "POST") != (match[2] == "reviews"):
            return self.reply(404)
        auth = self.headers.get_all("Authorization", [])
        app = self.server.studio
        reviewer = app.authenticate(auth[0]) if len(auth) == 1 else None
        if reviewer is None:
            return self.reply(401)
        headers: dict[str, str] = {}
        body = b""
        if self.command == "POST":
            for key in ("Content-Length", "Content-Type", "X-Submission", "X-Expected-Version"):
                values = self.headers.get_all(key, [])
                if len(values) != 1:
                    return self.reply(400)
                headers[key] = values[0]
            if "Transfer-Encoding" in self.headers or headers["Content-Type"] != "application/json":
                return self.reply(400)
            if not re.fullmatch(r"[1-9][0-9]{0,4}", headers["Content-Length"]):
                return self.reply(400)
            size = int(headers["Content-Length"])
            if size > MAX_RECEIPT:
                return self.reply(413)
            body = self.rfile.read(size)
            if len(body) != size:
                return self.reply(400)
        try:
            data = app.request(reviewer, match[1], match[2], headers, body)
        except PermissionError:
            return self.reply(403)
        except VersionConflict:
            return self.reply(409)
        except ValueError:
            return self.reply(400)
        except psycopg.errors.InsufficientPrivilege:
            return self.reply(403)
        except (psycopg.Error, RuntimeError):
            return self.reply(503)
        self.reply(200, data)

    do_GET = do_POST = handle_api


def main() -> None:
    with cluster() as owner:
        install(owner)
        studio = Studio(owner)
        with Server(studio) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                print(
                    f"Studio · {server.url} · ephemeral PostgreSQL only · keep this terminal private"
                )
                for name, token in studio.tokens.items():
                    print(f"{_MEMBERS[name]} / {name}: {token}")
                while True:
                    command = input("revoke alice | revoke ben | revoke cleo | quit > ")
                    if command == "quit":
                        break
                    if command.startswith("revoke ") and command[7:] in _MEMBERS:
                        revoke(owner, command[7:])
                        print("Membership removed.")
            except (EOFError, KeyboardInterrupt):
                pass
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
