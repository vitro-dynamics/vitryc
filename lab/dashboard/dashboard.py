"""Loopback workbench. Only explicit saves write to the local SQLite archive."""

from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import gzip
import io
import zlib
from pathlib import Path
import sqlite3
from vitryc.journal import history, archive, operations
from lab.studies import phase5, phase6
from lab import bridge
from vitryc.integrations import coding
from vitryc.rules import contracts
from vitryc import workspace, use_cases
from lab.payments.adapters import loads
from vitryc.adapters import document, policy_input, _fields, _id, _int
from vitryc.authorization.chains import trace
from vitryc.integrations import otel
from lab.dashboard import access
from vitryc.authorization import lifecycle
from lab.studies.phase4 import chain_cases, playbooks
from lab.studies.transfer import PROFILES, explore
from vitryc.rules.policy import evaluate
from lab.payments.core import verify
from lab.studies.experiments import EXPERIMENTS
from lab.payments.planner import analyze, plan
from lab.payments.scenarios import CASES, scenario


class Handler(BaseHTTPRequestHandler):
    server_version = "Vitryc"
    sys_version = ""

    def log_request(self, code="-", size="-"):
        # Never copy request targets, parameters or raw payloads into the access log.
        self.log_message("HTTP status=%s bytes=%s", code, size)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def handle(self):
        self.connection.settimeout(15)
        with workspace.using(getattr(self.server, "workspace", workspace.current.get())):
            self.read_only = getattr(self.server, "read_only", False)
            self.allow_ingest = not self.read_only and getattr(self.server, "allow_ingest", False)
            self.allow_otlp = not self.read_only and getattr(self.server, "allow_otlp", False)
            super().handle()

    def send_data(self, status, data, mime="application/json"):
        body = (json.dumps(data) if mime == "application/json" else data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        return (
            self.headers.get("Host") == host
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def authorize(self):
        if not self.allowed():
            self.send_error(403)
            return False
        self.username = None
        self.role = "operator"
        users = getattr(self.server, "users", None)
        if users is not None:
            identity = access.authenticate(users, self.headers.get("Authorization", ""))
            if identity is None:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="Vitryc local review"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            self.username, self.role = identity
        self.can_review = not self.read_only and self.role in ("operator", "reviewer")
        if self.role != "operator":
            self.read_only = True
            self.allow_ingest = self.allow_otlp = False
        return True

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == "/livez":
            return self.send_data(200, {"live": True})
        if self.path == "/readyz":
            state = operations.doctor(deep=False)
            try:
                from .graphql_api import execute

                result = execute(
                    {"query": "{__schema{queryType{name} mutationType{name}}}"},
                    allow_ingest=self.allow_ingest,
                )
                state["graphql"] = "ok" if result.get("data") and not result.get("errors") else "error"
            except (ImportError, OSError, ValueError, TypeError):
                state["graphql"] = "error"
            state["ready"] = state["ready"] and state["graphql"] == "ok"
            state.update(
                read_only=self.read_only, graphql_ingest=self.allow_ingest, otlp=self.allow_otlp
            )
            return self.send_data(200 if state["ready"] else 503, state)
        if not self.authorize():
            return
        if self.path == "/session":
            return self.send_data(
                200,
                dict(
                    reviewer=self.username,
                    role=self.role,
                    can_review=self.can_review,
                    read_only=self.read_only,
                ),
            )
        if self.path == "/trust-decisions":
            try:
                return self.send_data(
                    200, lifecycle.catalog(getattr(self.server, "guard_ledger", None))
                )
            except (OSError, ValueError, sqlite3.Error):
                return self.send_data(503, {"error": "Trust ledger unavailable"})
        pages = {
            "/trust": "trust.html",
            "/operations": "operations.html",
            "/builder": "builder.html",
            "/": "general.html",
            "/graphql": "graphql.html",
            "/payments": "index.html",
            "/chains": "chains.html",
            "/history": "history.html",
        }
        if self.path == "/schema.graphql":
            from lab.dashboard.schema import sdl

            return self.send_data(200, sdl(self.allow_ingest), "text/plain")
        if self.path == "/starter":
            return self.send_data(200, use_cases.starter()[1])
        if self.path == "/contracts":
            return self.send_data(200, contracts.catalog())
        if self.path == "/contract-example":
            return self.send_data(200, phase5.contract_demo())
        if self.path == "/coding-cases":
            return self.send_data(200, {k: coding.audit(v) for k, v in phase6.variations()})
        if self.path == "/history-example":
            return self.send_data(200, phase5.refund())
        if self.path == "/playbooks":
            return self.send_data(200, playbooks())
        if self.path == "/chain-cases":
            return self.send_data(200, chain_cases())
        if self.path in pages:
            name = pages[self.path]
            return self.send_data(
                200, Path(__file__).with_name(name).read_text(encoding="utf-8"), "text/html"
            )
        if self.path == "/domains":
            return self.send_data(
                200,
                {"profiles": PROFILES, "experiments": {k: v[0] for k, v in EXPERIMENTS.items()}},
            )
        if self.path.startswith("/experiments/"):
            experiment = EXPERIMENTS.get(self.path[len("/experiments/") :])
            if experiment:
                return self.send_data(200, experiment[1]())
        if self.path == "/poc":
            return self.send_data(200, bridge.catalog())
        if self.path == "/examples":
            return self.send_data(
                200, [{"name": case[0], "record": scenario(n)} for n, case in enumerate(CASES, 1)]
            )
        self.send_error(404)

    def do_POST(self):
        if not self.authorize():
            return
        if self.path == "/v1/traces" and not self.allow_otlp:
            return self.send_error(404)
        if self.path not in (
            "/v1/traces",
            "/verify",
            "/graphql",
            "/claim",
            "/draft",
            "/analyze",
            "/evaluate",
            "/explore",
            "/chain",
            "/snapshot",
            "/poc",
            "/poc-graph",
            "/compare",
            "/save",
            "/runs",
            "/investigations",
            "/reviews",
            "/review-export",
            "/trust-replay",
            "/recall",
        ):
            return self.send_error(404)
        if self.path == "/save" and self.read_only:
            return self.send_data(403, {"error": "Journal writes disabled by operator"})
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            if (
                self.headers.get_all("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                raise ValueError("Use one explicit Content-Length without transfer encoding")
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 65536:
                raise ValueError("Use a record of 1 to 65536 bytes")
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("Incomplete request")
            encoding = self.headers.get("Content-Encoding", "identity").lower()
            if self.path == "/v1/traces" and encoding == "gzip":
                try:
                    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                        body = stream.read(65537)
                except (OSError, EOFError, zlib.error):
                    raise ValueError("Invalid gzip export") from None
                if len(body) > 65536:
                    raise ValueError("Expanded export exceeds 64 KiB")
            elif encoding != "identity":
                return self.send_error(415)
            text = body.decode("utf-8")
            if self.path == "/v1/traces":
                try:
                    otel.receive(document(text))
                except archive.VersionConflict:
                    return self.send_data(
                        503, {"message": "Retry the batch after the current observation"}
                    )
                return self.send_data(200, {})
            if self.path == "/graphql":
                try:
                    from lab.dashboard.graphql_api import execute
                except ModuleNotFoundError:
                    return self.send_data(
                        503,
                        {
                            "errors": [
                                {
                                    "message": "Install the locked dependencies with poetry sync or use Compose."
                                }
                            ]
                        },
                    )
                result = execute(document(text), allow_ingest=self.allow_ingest)
                return self.send_data(200 if "data" in result else 400, result)
            if self.path == "/draft":
                return self.send_data(200, contracts.preview(document(text)))
            if self.path == "/claim":
                req = document(text)
                _fields(req, "doc", "contract", "at", "known")
                return self.send_data(200, contracts.claim(**req))
            if self.path == "/compare":
                req = document(text)
                _fields(req, "doc", "target", "at", "before", "after")
                change = history.compare(**req)
                current = history.snapshot(req["doc"], req["target"], req["at"], req["after"])
                return self.send_data(200, {"change": change, "snapshot": current})
            if self.path == "/poc":
                req = document(text)
                _fields(req, "case", "through")
                return self.send_data(200, bridge.replay(_id(req["case"]), _int(req["through"])))
            if self.path == "/poc-graph":
                req = document(text)
                _fields(req, "case")
                return self.send_data(200, bridge.graph(_id(req["case"])))
            if self.path == "/snapshot":
                req = document(text)
                _fields(req, "doc", "target", "at", "known")
                return self.send_data(
                    200, history.snapshot(req["doc"], req["target"], req["at"], req["known"])
                )
            if self.path == "/save":
                return self.send_data(200, archive.save(document(text)))
            if self.path == "/trust-replay":
                req = document(text)
                _fields(req, "decision_id")
                return self.send_data(
                    200,
                    lifecycle.playback(
                        getattr(self.server, "guard_ledger", None), req["decision_id"]
                    ),
                )
            if self.path in ("/review-export", "/reviews"):
                from vitryc.journal import reviews

                req = document(text)
                if self.path == "/review-export":
                    _fields(req, "run", "version")
                    return self.send_data(200, reviews.export(**req))
                if not self.can_review:
                    return self.send_data(403, {"error": "Review writes disabled"})
                _fields(req, "run", "version", "reviewer", "disposition", "note")
                if self.username is not None:
                    req["reviewer"] = self.username
                return self.send_data(200, reviews.add(**req))
            if self.path == "/investigations":
                req = document(text)
                _fields(req, "offset")
                return self.send_data(200, operations.investigations(req["offset"]))
            if self.path == "/runs":
                return self.send_data(200, archive.catalog())
            if self.path == "/recall":
                req = document(text)
                _fields(req, "run", "version")
                return self.send_data(200, archive.load(_id(req["run"]), _int(req["version"])))
            if self.path == "/chain":
                return self.send_data(200, trace(document(text)))
            if self.path == "/explore":
                request = document(text)
                if not isinstance(request, dict) or set(request) != {"domain", "evidence"}:
                    raise ValueError("Expected domain and evidence")
                return self.send_data(200, explore(request["domain"], request["evidence"]))
            if self.path == "/evaluate":
                return self.send_data(200, evaluate(**policy_input(text)))
            evidence = loads(text)
            if self.path == "/analyze":
                result = analyze(evidence)
                result["plan"] = plan(evidence)
                # Keep exact integer values when the browser applies a simulated response.
                for query in result["queries"].values():
                    for branch in query["responses"]:
                        branch["json"] = json.dumps(branch.pop("evidence"), indent=2)
                return self.send_data(200, result)
            self.send_data(200, asdict(verify(evidence)))
        except (OSError, sqlite3.Error, OverflowError):
            self.send_data(
                500, {"error": "Local archive unavailable. Check data volume or version."}
            )
        except (ValueError, RecursionError) as error:
            self.send_data(400, {"error": str(error)})


def serve(
    port,
    *,
    container=False,
    allow_ingest=False,
    read_only=False,
    allow_otlp=False,
    users=None,
    guard_ledger=None,
):
    if guard_ledger is not None and not users:
        raise ValueError("Trust ledger playback requires local accounts")
    # Compose publishes this port only on the host's loopback address.
    address = "0.0.0.0" if container else "127.0.0.1"
    with ThreadingHTTPServer((address, port), Handler) as server:
        server.guard_ledger = guard_ledger
        server.workspace = workspace.current.get()
        server.allow_ingest = allow_ingest
        server.read_only = read_only
        server.users = users
        server.allow_otlp = allow_otlp
        print(f"Open http://127.0.0.1:{server.server_port}/  •  Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
