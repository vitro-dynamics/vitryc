"""Private, single-origin Studio API with DevTools execution routes and Electric Shape proxy."""

from __future__ import annotations

import json
import os
import re
from secrets import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from vitryc.adapters import document
from vitryc.capture import validate
from vitryc.execution import RUNNERS, ExecutionStore, RunnerRegistry, compare_runs
from vitryc.fork_guard import ForkUnavailable
from vitryc.playback import MAX_BYTES, MAX_RECEIPT
from vitryc.sdk._audit_common import resolve_runner
from vitryc.sdk.attribution import attribute_action
from vitryc.sdk.evidence_audit import build_audit_report, ranked_context_audit, tool_robustness_audit
from vitryc.sdk.suggest import auto_localize, suggest_fixes

from . import devtools, electric_proxy
from .analytics import report
from .errors import Conflict, Forbidden, NotFound, Unauthorized
from .event_bus import ProjectEventBus
from .evidence import playback, template
from .experiments import Experiments

try:
    import psycopg

    _STORAGE_ERRORS: tuple[type[BaseException], ...] = (psycopg.Error, RuntimeError, OSError)
except ImportError:
    _STORAGE_ERRORS = (RuntimeError, OSError)

try:
    from . import graphql_api
except ImportError:
    graphql_api = None  # type: ignore[assignment]

try:
    from .notify import revision
except ImportError:
    def revision(store: Store, token: str, project: str, client: Any) -> dict[str, Any]:
        return store.revision(token, project)


Json = dict[str, Any]
Store = Any
ROUTE = re.compile(
    r"/api/projects/([0-9a-f-]{36})/"
    r"(graphql(?:/schema)?|overview|template|members|activity|revision|report|captures|playbacks"
    r"|runs(?:/([A-Za-z0-9_-]{1,128})(/fork)?)?|compare|electric/status|shapes/([a-z_]{1,32})"
    r"|cases/([0-9a-f-]{36})(/reviews)?)"
)
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".md": "text/plain; charset=utf-8",
}
GUIDES = ("Electric",)


def static_files(web: Path, tools: Path) -> dict[str, Path]:
    mapping = {
        "/": web / "index.html",
        "/app.css": web / "app.css",
        "/app.js": web / "app.js",
        "/favicon.ico": web / "favicon.ico",
        "/icon.svg": web / "icon.svg",
        "/apple-icon.png": web / "apple-icon.png",
    }
    for font in ("geist", "geist-mono", "doto"):
        mapping[f"/{font}.woff2"] = web.parent / "fonts" / f"{font}.woff2"
    # Only the bundled page is exposed; never serve prompts, captures or local model files.
    if (web / "Neural.html").is_file():
        mapping["/tools/Neural.html"] = web / "Neural.html"
    if not tools.is_dir():
        return mapping
    for name in ("Studio", "Builder", "Pilot"):
        path = tools / f"{name}.html"
        if path.is_file():
            mapping[f"/tools/{name}.html"] = path
    for name in GUIDES:
        path = tools / f"{name}.md"
        if path.is_file():
            mapping[f"/tools/{name}.md"] = path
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
    client: Any,
    *,
    executions: ExecutionStore | None = None,
    run_id: str | None = None,
    query: dict[str, str] | None = None,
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
        access(store, token, project, {"owner", "reviewer", "viewer"})
        return report(store.overview(token, project))
    if action == "electric/status":
        access(store, token, project, {"owner", "reviewer", "viewer"})
        return electric_proxy.status()
    if action == "runs" or action.startswith("runs/"):
        access(store, token, project, {"owner", "reviewer", "viewer"})
        if executions is None:
            return {"runs": []} if run_id is None else (_ for _ in ()).throw(NotFound)
        if run_id is not None:
            run = executions.get_run(run_id)
            if run is None:
                raise NotFound
            return run.to_dict()
        return {"runs": executions.list_runs()}
    if action == "compare":
        access(store, token, project, {"owner", "reviewer", "viewer"})
        if executions is None or not query:
            raise ValueError("Specify original and experiment run IDs")
        orig_id = query.get("original", "")
        exp_id = query.get("experiment", "")
        orig = executions.get_run(orig_id)
        exp = executions.get_run(exp_id)
        if orig is None or exp is None:
            raise NotFound
        return compare_runs(orig, exp)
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
        client: Any = None,
        executions: ExecutionStore | None = None,
        runners: RunnerRegistry | None = None,
        runner_owner: tuple[str, str] | None = None,
        experiments: Experiments | None = None,
        local_owner_token: str | None = None,
    ) -> None:
        self.store = store
        self.assets = assets
        self.client = client
        self.executions = executions
        self.runners = runners if runners is not None else RUNNERS
        self.runner_owner = runner_owner
        self.experiments = experiments
        self.local_owner_token = local_owner_token
        self.events = ProjectEventBus()
        bind_host = os.getenv("VITRYC_STUDIO_BIND", "127.0.0.1")
        if bind_host not in ("127.0.0.1", "0.0.0.0"):
            raise ValueError("VITRYC_STUDIO_BIND must be 127.0.0.1 or 0.0.0.0")
        super().__init__((bind_host, port), Handler)
        self.host = "127.0.0.1" if self.server_port == 80 else f"127.0.0.1:{self.server_port}"
        self.url = "http://" + self.host

    def shutdown(self) -> None:
        self.events.close()
        super().shutdown()

    def server_close(self) -> None:
        self.events.close()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 10

    def log_message(self, format: str, *args: object) -> None:
        pass  # No private request targets, exception strings, credentials or payloads.

    def reply(
        self,
        code: int,
        data: bytes,
        mime: str = "application/json",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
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
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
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

    def _split_target(self) -> tuple[str, dict[str, str]]:
        parts = urlsplit(self.path)
        flat = {k: v[0] for k, v in parse_qs(parts.query).items() if v}
        return parts.path, flat

    def api(self) -> Json | tuple[int, bytes, dict[str, str]]:
        store = self.server.store
        path, query = self._split_target()
        # Local-first loopback bootstrap: Host & Origin already verified in dispatch().
        if path == "/api/local-session" and self.command in ("GET", "POST"):
            if not self.server.local_owner_token:
                raise NotFound
            return {"mode": "local-first", "token": self.server.local_owner_token}
        token = self.token()
        owner = self.server.runner_owner
        if owner and not compare_digest(token.encode(), owner[1].encode()):
            raise Unauthorized
        if path == "/api/me" and self.command == "GET":
            account = store.me(token)
            lab = self.server.experiments
            if lab and any(p["id"] == lab.project and p["role"] != "writer"
                           for p in account["projects"]):
                account = {**account, "experiment": {"project": lab.project, "agent": lab.agent}}
            return {
                **account,
                "settings": store.settings.public(),
                "electric": electric_proxy.status(),
            }
        m = ROUTE.fullmatch(path)
        if not m:
            raise NotFound
        project, action, run_id, run_fork, shape_table, case, review = m.groups()
        if owner and project != owner[0]:
            raise Forbidden
        if str(UUID(project)) != project or (case and str(UUID(case)) != case):
            raise NotFound
        # A trace store has one operator-selected project, not one copy per membership.
        lab = self.server.experiments
        executions = self.server.executions if lab is None or project == lab.project else None
        if shape_table is not None:
            if self.command != "GET":
                raise NotFound
            access(store, token, project, {"owner", "reviewer", "viewer"})
            return electric_proxy.proxy_shape(shape_table, project, query)
        if action == "graphql/schema":
            if self.command != "GET" or graphql_api is None:
                raise NotFound
            access(store, token, project, {"owner", "writer", "reviewer", "viewer"})
            return (
                200,
                graphql_api.schema_sdl().encode("utf-8"),
                {"_mime": "text/plain; charset=utf-8"},
            )
        if run_fork:
            if self.command != "POST" or not run_id:
                raise NotFound
            access(store, token, project, {"owner", "reviewer"})
            if executions is None:
                raise NotFound
            try:
                res = devtools.fork_stored_run(
                    executions, run_id, self.body(MAX_BYTES), runners=self.server.runners
                )
            except KeyError as exc:
                raise NotFound from exc
            self._notify_project(store, token, project, "run.forked", {"run_id": res["run"]["id"]})
            return res
        post = (
            action in ("playbacks", "captures", "graphql")
            or bool(review)
            or (action == "members" and self.command == "POST")
        )
        if post != (self.command == "POST"):
            raise NotFound
        if not post:
            return read(
                store,
                token,
                project,
                action,
                case,
                self.server.client,
                executions=executions,
                run_id=run_id,
                query=query,
            )
        if action == "graphql":
            if graphql_api is None:
                raise NotFound
            role = access(store, token, project, {"owner", "writer", "reviewer", "viewer"})
            gql_body = self.body(graphql_api.MAX_BODY)
            sub = graphql_api.parse_subscription(gql_body, role)
            if sub is not None:
                return ("_gql_sse", project, token, sub)

            def _ser_span(s: Json) -> Json:
                return {
                    **s,
                    "inputJson": json.dumps(s.get("input")) if s.get("input") is not None else None,
                    "outputJson": json.dumps(s.get("output")) if s.get("output") is not None else None,
                    "contextJson": json.dumps(s.get("context")) if s.get("context") is not None else None,
                }

            def _ser_run(r: Json) -> Json:
                spans = [_ser_span(s) for s in r.get("spans", [])]
                return {
                    **r,
                    "mode": r.get("mode", "recorded"),
                    "span_count": r.get("span_count", len(spans)),
                    "decisionJson": json.dumps(r.get("decision")) if r.get("decision") is not None else None,
                    "evidenceJson": json.dumps(r.get("evidence")) if r.get("evidence") is not None else None,
                    "overridesJson": json.dumps(r.get("overrides", {})),
                    "spans": spans,
                }

            def _ser_cmp(c: Json) -> Json:
                return {
                    **c,
                    "mode": c.get("mode", "reexecution"),
                    "summaryJson": json.dumps(c["summary"]),
                    "stepsJson": json.dumps(c["steps"]),
                }

            def _get_run(info: Any, id: str) -> Json:
                if executions is None:
                    raise NotFound
                found = executions.get_run(id)
                if found is None:
                    raise NotFound
                result = _ser_run(found.to_dict())
                if role in ("owner", "reviewer") and lab and lab.reviews:
                    result["recordReview"] = lambda info: lab.reviews.lookup(found)
                return result

            def _compare(info: Any, original: str, experiment: str) -> Json:
                if executions is None:
                    raise NotFound
                left = executions.get_run(original)
                right = executions.get_run(experiment)
                if left is None or right is None:
                    raise NotFound
                return _ser_cmp(compare_runs(left, right))

            def _fork_run(info: Any, runId: str, input: Json) -> Json:
                if executions is None:
                    raise NotFound
                overrides = document(input["overridesJson"])
                if not isinstance(overrides, dict):
                    raise ValueError("overridesJson must decode to a JSON object")
                req_body: Json = {
                    "from_span": input["fromSpan"],
                    "overrides": overrides,
                    "allow_side_effects": bool(input.get("allowSideEffects", False)),
                }
                if input.get("name") is not None:
                    req_body["name"] = input["name"]
                try:
                    res = devtools.fork_stored_run(
                        executions, runId, req_body, runners=self.server.runners
                    )
                except KeyError as exc:
                    raise NotFound from exc
                self._notify_project(
                    store, token, project, "run.forked", {"run_id": res["run"]["id"]}
                )
                return {"run": _ser_run(res["run"]), "comparison": _ser_cmp(res["comparison"])}

            def _ser_suggestion(item: Json) -> Json:
                return {
                    "span_id": item["span_id"],
                    "seq": item["seq"],
                    "name": item["name"],
                    "kind": item["kind"],
                    "effect": item["effect"],
                    "score": item["score"],
                    "reasons": list(item.get("reasons", [])),
                    "currentOutputJson": (
                        json.dumps(item["current_output"])
                        if item.get("current_output") is not None
                        else None
                    ),
                    "suggestedOverrideJson": (
                        json.dumps(item["suggested_override"])
                        if item.get("suggested_override") is not None
                        else None
                    ),
                }

            def _suggest_fixes(info: Any, runId: str, limit: int | None = None) -> list[Json]:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                bounded = max(1, min(int(limit or 5), 10))
                return [_ser_suggestion(s) for s in suggest_fixes(found, limit=bounded)]

            def _audit_run(info: Any, runId: str) -> str:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                return json.dumps(build_audit_report(found))

            def _attribute_run(info: Any, runId: str, interactions: bool | None = None) -> str:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                runner_name, runner = resolve_runner(found, self.server.runners)
                if runner is None:
                    raise ForkUnavailable(
                        f"No registered runner for '{runner_name}'; showing structural attribution only."
                    )
                res = attribute_action(
                    found,
                    store=executions,
                    agent_fn=runner,
                    run_counterfactuals=True,
                    interactions=bool(interactions),
                )
                self._notify_project(store, token, project, "run.audited", {"run_id": runId})
                return json.dumps(res)

            def _run_tool_robustness_audit(info: Any, runId: str, spanId: str | None = None) -> str:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                _, runner = resolve_runner(found, self.server.runners)
                res = tool_robustness_audit(executions, runId, span_id=spanId, agent_fn=runner)
                if res.get("mode") == "executed":
                    self._notify_project(store, token, project, "run.audited", {"run_id": runId})
                return json.dumps(res)

            def _run_context_audit(info: Any, runId: str, spanId: str | None = None) -> str:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                _, runner = resolve_runner(found, self.server.runners)
                res = ranked_context_audit(executions, runId, span_id=spanId, agent_fn=runner)
                if res.get("mode") == "executed":
                    self._notify_project(store, token, project, "run.audited", {"run_id": runId})
                return json.dumps(res)

            def _auto_localize(info: Any, runId: str, maxCandidates: int | None = None) -> Json:
                if executions is None:
                    raise NotFound
                found = executions.get_run(runId)
                if found is None:
                    raise NotFound
                runner_name = str(found.metadata.get("vitryc_runner") or found.name)
                runner = self.server.runners.get(runner_name)
                if runner is None:
                    raise ForkUnavailable(
                        f"No registered runner for '{runner_name}'; cannot run guarded auto-localization."
                    )
                bounded = max(1, min(int(maxCandidates or 3), 6))
                loc = auto_localize(
                    executions,
                    runId,
                    agent_fn=runner,
                    max_candidates=bounded,
                )
                self._notify_project(
                    store,
                    token,
                    project,
                    "run.localized",
                    {"run_id": runId},
                )
                return {
                    "run_id": loc["run_id"],
                    "span_count": loc["span_count"],
                    "suspects": [_ser_suggestion(s) for s in loc["suspects"]],
                    "tested": loc["tested"],
                    "confirmed": loc["confirmed"],
                }

            def _manage_member(info: Any, input: Json) -> Json:
                payload = {k: v for k, v in input.items() if v is not None}
                res = store.manage(token, project, payload)
                self._notify_project(store, token, project, "member.updated", {})
                return res

            def _submit_playback(info: Any, requestJson: str) -> Json:
                res = write(store, token, project, "playbacks", None, document(requestJson))
                self._notify_project(store, token, project, "playback.submitted", {})
                return res

            def _submit_capture(info: Any, input: Json) -> Json:
                res = write(store, token, project, "captures", None, input)
                self._notify_project(store, token, project, "capture.submitted", {})
                return res

            def _submit_review(info: Any, caseId: str, input: Json) -> Json:
                res = store.append(token, project, caseId, input)
                self._notify_project(store, token, project, "review.submitted", {"case_id": caseId})
                return res

            return graphql_api.execute(
                gql_body,
                role,
                {
                    "overview": lambda info: store.overview(token, project),
                    "case": lambda info, id: store.detail(token, project, id),
                    "activity": lambda info: store.activity(token, project),
                    "members": lambda info: store.members(token, project),
                    "electricStatus": lambda info: electric_proxy.status(),
                    "runs": lambda info: (
                        [_ser_run({**row, "spans": []}) for row in executions.list_runs()]
                        if executions is not None
                        else []
                    ),
                    "run": _get_run,
                    "compareRuns": _compare,
                    "suggestFixes": _suggest_fixes,
                    "auditRun": _audit_run,
                    "autoLocalize": _auto_localize,
                    "attributeRun": _attribute_run,
                    "runContextAudit": _run_context_audit,
                    "runToolRobustnessAudit": _run_tool_robustness_audit,
                    "submitPlayback": _submit_playback,
                    "submitCapture": _submit_capture,
                    "submitReview": _submit_review,
                    "manageMember": _manage_member,
                    "forkRun": _fork_run,
                    **(lab.fields(project, executions, self.server.runners) if lab else {}),
                },
            )
        roles = {"owner"}
        if review:
            roles.add("reviewer")
        elif action == "captures":
            roles.add("writer")
        access(store, token, project, roles)
        res = write(
            store, token, project, action, case, self.body(MAX_RECEIPT if review else MAX_BYTES)
        )
        self._notify_project(store, token, project, f"{action}.updated", {})
        return res

    def _notify_project(
        self, store: Store, token: str, project: str, event_type: str, extra: Json
    ) -> None:
        try:
            rev = store.revision(token, project)["revision"]
        except Exception:
            rev = None
        self.server.events.publish(
            project,
            "revision",
            {"revision": rev, "type": event_type, **extra},
        )

    def _stream_graphql_subscription(
        self, project: str, token: str, sub: tuple[Any, Any, str | None]
    ) -> None:
        """Stream a validated GraphQL Subscription over Server-Sent Events (graphql-sse)."""
        import queue

        assert graphql_api is not None
        document, variables, op_name = sub
        initial_rev = revision(self.server.store, token, project, self.server.client)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        q = self.server.events.subscribe(project)

        def push(event_payload: Json) -> None:
            resolved = graphql_api.execute_subscription_event(
                document, variables, op_name, event_payload
            )
            frame = f"event: next\ndata: {json.dumps(resolved, separators=(',', ':'))}\n\n"
            self.wfile.write(frame.encode("utf-8"))
            self.wfile.flush()

        try:
            push({"revision": initial_rev["revision"], "type": "connected", "project": project})
            while True:
                try:
                    msg = q.get(timeout=15.0)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                if msg is None:
                    self.wfile.write(b"event: complete\ndata: {}\n\n")
                    self.wfile.flush()
                    break
                data = msg["data"]
                push(
                    {
                        "revision": data.get("revision"),
                        "type": str(data.get("type", "revision")),
                        "project": project,
                    }
                )
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.server.events.unsubscribe(project, q)

    def dispatch(self) -> None:
        if self.headers.get_all("Host") != [self.server.host] or self.headers.get_all(
            "Origin", []
        ) not in ([], [self.server.url]):
            return self.error(403, "Use the exact local Studio address")
        path, _ = self._split_target()
        if self.command == "GET" and path in self.server.assets:
            asset = self.server.assets[path]
            try:
                data = asset.read_bytes()
            except OSError:
                return self.error(503, "Build the interface before starting Studio")
            return self.reply(200, data, TYPES[asset.suffix])
        self.respond_api()

    def respond_api(self) -> None:
        try:
            result = self.api()
            if isinstance(result, tuple):
                if result[0] == "_gql_sse":
                    return self._stream_graphql_subscription(result[1], result[2], result[3])
                code, raw_bytes, extra = result
                headers = dict(extra)
                mime = headers.pop("_mime", "application/json")
                return self.reply(code, raw_bytes, mime, headers)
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
        except ForkUnavailable as exc:
            return self.error(422, str(exc))
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            return self.error(400, "Invalid input. Check the schema, scope and evidence.")
        except _STORAGE_ERRORS:
            return self.error(
                503, "Storage unavailable; retry the same submission after checking history"
            )
        self.reply(200, data)

    do_GET = do_POST = dispatch
