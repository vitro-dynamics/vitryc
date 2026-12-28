"""Real HTTP + private PostgreSQL. Add --live to include isolated Electric."""

import hashlib
import secrets
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from . import sandbox
from .check import cluster, install
from .hosted import Server, Studio, revoke
from .live import _DB_PORT, _HTTP_PORT, _electric, _until

_LIVE = "--inside-live" in sys.argv
_RECEIPT = Path(__file__).with_name("studio-example.json").read_bytes()


class HostedChecks(unittest.TestCase):
    def setUp(self) -> None:
        stack = self.enterContext(ExitStack())
        if (_LIVE or "--inside" in sys.argv) and not sandbox.isolated():
            raise RuntimeError("Electric requires the private sandbox")
        self.owner = stack.enter_context(cluster(_DB_PORT if _LIVE else 0))
        install(self.owner)
        self.app = Studio(self.owner)
        if _LIVE:
            storage = Path(stack.enter_context(TemporaryDirectory(dir="/tmp")))
            password, secret = secrets.token_hex(24), secrets.token_hex(24)
            with psycopg.connect(self.owner) as db:
                db.execute(
                    sql.SQL("ALTER ROLE projection_reader PASSWORD {}").format(
                        sql.Literal(password)
                    )
                )
            stack.enter_context(_electric(password, secret, storage))
            self.app.electric = stack.enter_context(
                httpx.Client(
                    base_url=f"http://127.0.0.1:{_HTTP_PORT}",
                    params={"secret": secret},
                    trust_env=False,
                )
            )
        server = stack.enter_context(Server(self.app))
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        self.http = stack.enter_context(httpx.Client(base_url=server.url, trust_env=False))
        self.alice = self.auth("alice")
        self.ben = self.auth("ben")
        self.cleo = self.auth("cleo")

    def auth(self, name: str) -> dict[str, str]:
        return {"Authorization": "Bearer " + self.app.tokens[name]}

    def test_review_loop(self) -> None:
        api = "/projects/refund/"
        for path in ("/", "/hosted.js"):
            response = self.http.get(path)
            self.assertEqual(response.status_code, 200)
            for token in self.app.tokens.values():
                self.assertNotIn(token, response.text)
        for route in ("history", "packet", "versions"):
            self.assertEqual(self.http.get(api + route).status_code, 401)
            self.assertEqual(self.http.get(api + route, headers=self.cleo).status_code, 403)
        self.assertEqual(
            self.http.get(api + "versions?where=true", headers=self.alice).status_code, 404
        )
        for header in ({"Origin": "http://example.org"}, {"Host": "example.org"}):
            self.assertEqual(
                self.http.get(api + "packet", headers=self.alice | header).status_code, 403
            )
        packet = self.http.get(api + "packet", headers=self.alice)
        self.assertEqual(packet.headers["cache-control"], "no-store")
        self.assertEqual(packet.json()["run"], "dispute-S17")
        self.assertEqual(
            hashlib.sha256(packet.content).hexdigest(),
            self.http.get(api + "history", headers=self.ben).json()["pin"],
        )
        self.assertEqual(
            self.http.get(api + "history", headers={"Authorization": "Bearer invalid"}).status_code,
            401,
        )
        self.assertEqual(
            self.http.get(api + "versions", headers=self.ben).json(),
            {"versions": [] if _LIVE else None},
        )
        submission = {
            "X-Submission": str(uuid4()),
            "X-Expected-Version": "0",
            "Content-Type": "application/json",
        }

        def post(auth: dict[str, str], data: bytes = _RECEIPT) -> httpx.Response:
            return self.http.post(api + "reviews", headers=submission | auth, content=data)

        self.assertEqual(post({}).status_code, 401)
        self.assertEqual(post(self.cleo).status_code, 403)
        self.assertEqual(post(self.alice, b"x" * 32769).status_code, 413)
        self.assertEqual(
            post(self.alice, _RECEIPT.replace(b"violation", b"clear")).status_code, 400
        )
        self.assertEqual(post(self.alice, _RECEIPT.replace(b"7f128", b"00128")).status_code, 400)
        self.assertEqual(
            post(self.alice, _RECEIPT.replace(b"{", b'{"reviewer":"ben",')).status_code, 400
        )
        for _ in range(2):
            self.assertEqual(post(self.alice).json(), {"version": 1, "reviewer": "alice"})
        self.assertEqual(post(self.ben).status_code, 409)
        self.assertEqual(post(self.alice, _RECEIPT.replace(b"Check", b"Verify")).status_code, 409)
        self.assertEqual(
            post(self.ben | {"X-Expected-Version": "1"}).json(), {"version": 2, "reviewer": "ben"}
        )
        revoke(self.owner, "alice")
        for route in ("history", "packet", "versions"):
            self.assertEqual(self.http.get(api + route, headers=self.alice).status_code, 403)
        self.assertEqual(post(self.alice).status_code, 403)
        history = self.http.get(api + "history", headers=self.ben).json()
        self.assertEqual([row["reviewer"] for row in history["entries"]], ["alice", "ben"])
        self.assertEqual(history["entries"][0]["review"]["note"], "Check the corrected amount.")
        self.assertEqual(
            self.http.get("/projects/control/history", headers=self.cleo).json()["entries"], []
        )
        for role in ("alice", "cleo"):
            with psycopg.connect(make_conninfo(self.owner, user=role)) as db:
                self.assertEqual(db.execute("SELECT * FROM vitryc_private.reviews").fetchall(), [])
        if _LIVE:
            _until(
                lambda: (
                    self.http.get(api + "versions", headers=self.ben).json() == {"versions": [1, 2]}
                ),
                "authorized notifications",
            )
            self.assertEqual(
                self.http.get("/projects/control/versions", headers=self.cleo).json(),
                {"versions": []},
            )

        # Delay one notification across revocation. Simulate an upstream error too:
        # the response must not expose the private shape URL or credentials.
        def upstream(request: httpx.Request) -> httpx.Response:
            if request.url.params["params[1]"] == str(self.app.projects["control"].project):
                return httpx.Response(503, text="unavailable")
            revoke(self.owner, "ben")
            return httpx.Response(200, json=[{"headers": {"control": "up-to-date"}}])

        with httpx.Client(
            base_url="https://private.invalid",
            params={"secret": "private-key"},
            transport=httpx.MockTransport(upstream),
        ) as fake:
            self.app.electric = fake
            failure = self.http.get("/projects/control/versions", headers=self.cleo)
            self.assertEqual((failure.status_code, failure.content), (503, b"{}"))
            self.assertEqual(self.http.get(api + "versions", headers=self.ben).status_code, 403)


if __name__ == "__main__":
    if "--live" in sys.argv or "--isolated" in sys.argv:
        mode = "--inside-live" if "--live" in sys.argv else "--inside"
        raise SystemExit(sandbox.run("engineering.electric.check_hosted", [mode, "-v"]))
    unittest.main(argv=[a for a in sys.argv if a not in ("--inside", "--inside-live")])
