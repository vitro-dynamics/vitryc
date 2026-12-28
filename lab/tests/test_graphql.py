"""Exercise the actual HTTP service, not just the schema builder."""

import importlib.util
import re
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from http.client import HTTPConnection
from socket import socketpair
from types import SimpleNamespace

from vitryc import Vitryc, sdk
from vitryc.journal import archive
from vitryc.authorization import chains
from lab.dashboard import dashboard
from lab.studies import phase4, phase5


@unittest.skipUnless(importlib.util.find_spec("graphql"), "Install graphql-core with poetry sync")
class GraphQL(unittest.TestCase):
    def request(self, path, payload=None, expected=200):
        # Exercise HTTP framing without binding a port on the shared host.
        class QuietHandler(dashboard.Handler):
            def log_message(self, *args):
                pass

        client, server = socketpair()

        def handle():
            with server:
                QuietHandler(
                    server,
                    ("127.0.0.1", 0),
                    getattr(self, "server", SimpleNamespace(server_port=8765)),
                )

        thread = Thread(target=handle, daemon=True)
        thread.start()
        conn = HTTPConnection("127.0.0.1", 8765)
        conn.sock = client
        client.settimeout(5)
        try:
            auth = getattr(self, "auth", {})
            if payload is None:
                conn.request("GET", path, headers=auth)
            else:
                conn.request(
                    "POST",
                    path,
                    json.dumps(payload).encode(),
                    {"Content-Type": "application/json", **auth},
                )
            with conn.getresponse() as response:
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
                self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
                self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
                body = response.read().decode()
                self.assertEqual(response.status, expected, body[:512])
                return body
        finally:
            conn.close()
            thread.join(5)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "journal.sqlite"
        env = patch.dict("os.environ", {"VITRYC_DB": str(self.db)})
        env.start()
        self.addCleanup(env.stop)

    def post(self, payload, path="/graphql", expected=200):
        return json.loads(self.request(path, payload, expected))

    def test_schema_explorer_and_introspection(self):
        from graphql import get_introspection_query

        self.assertIn("GraphQL explorer", self.request("/graphql"))
        self.assertIn("type Query", self.request("/schema.graphql"))
        schema = self.post({"query": get_introspection_query()})["data"]["__schema"]
        self.assertIsNone(schema["mutationType"])
        query = next(t for t in schema["types"] if t["name"] == "Query")
        self.assertTrue(all(f["description"] for f in query["fields"]))
        self.assertIn("verify", {f["name"] for f in query["fields"]})

    def test_demo_and_no_implicit_storage(self):
        result = self.post(
            {
                "query": """query Compare { first:demo { status missing } later:demo(known:50){status}
            corrected:demo(known:70){status failed} runs {run} paymentCases{id}
            codingCases{name timingBasis executionStatus} }"""
            }
        )["data"]
        self.assertEqual(result["first"], {"status": "unknown", "missing": ["review"]})
        self.assertEqual(result["later"]["status"], "clear")
        self.assertEqual(result["corrected"], {"status": "violation", "failed": ["review"]})
        self.assertEqual(len(result["paymentCases"]), 97)
        self.assertEqual(result["codingCases"][0]["executionStatus"], "unknown")
        self.assertEqual(result["runs"], [])
        self.assertFalse(self.db.exists())

    def test_verify_plan_and_json_parity(self):
        trace = json.loads(Path("lab/fixtures/dispatch.json").read_text())
        payload = {
            "query": """query One($trace:TraceInput!,$known:Tick!){
          verify(contract:"dispatch-v1",trace:$trace,at:2,known:$known){status evidenceState missingLinks next}
          suggest(contract:"dispatch-v1",trace:$trace,at:2,known:$known,exact:true,
            offers:[{event:"reserve",field:"reserved",choices:[5,8],permitted:false,cost:1,exposure:1}]){
            status observedStatus basis next{event} stop
          }
        }""",
            "operationName": "One",
            "variables": {"trace": trace, "known": 3},
        }
        r = self.post(payload)["data"]
        self.assertEqual(r["verify"]["status"], "unknown")
        self.assertEqual(
            r["suggest"],
            dict(
                status="clear", observedStatus="unknown", basis="model", next=None, stop="decided"
            ),
        )
        for cut in [3, 4]:
            payload["variables"]["known"] = cut
            result = self.post(payload)["data"]["verify"]
            rest = self.post(dict(doc=trace, contract="dispatch-v1", at=2, known=cut), "/claim")
            self.assertEqual(result["status"], rest["status"])
            self.assertEqual(result["next"], rest["next"])
        trace["events"][1]["requires"] = []
        gap = self.post(payload)["data"]
        self.assertEqual(gap["verify"]["status"], "unknown")
        self.assertEqual(gap["verify"]["missingLinks"], ["dispatch requires reserve"])
        self.assertEqual(gap["suggest"]["stop"], "resolve contract bindings first")

    def test_saved_snapshot_and_compare(self):
        doc = phase5.contract_demo()
        archive.save(doc)
        data = self.post(
            {
                "query": """query Archive($r:ID!){
            snapshot(run:$r,version:1,target:"settle",at:41,known:43){status contract events{id facts}}
            compare(run:$r,version:1,target:"settle",at:41,before:50,after:70){before after revised}
            runs {run version savedUtc}
        }""",
                "variables": {"r": doc["run"]},
            }
        )["data"]
        self.assertEqual(data["snapshot"]["contract"], "refund-v1")
        self.assertNotIn("review", [r["id"] for r in data["snapshot"]["events"]])
        self.assertEqual(
            data["compare"], dict(before="clear", after="violation", revised=["review"])
        )
        self.assertEqual(len(data["runs"]), 1)

    def test_chain_queries_match_existing_tracer(self):
        fields = "status missing conflict violations ignored path { id kind parent at }"
        cases = self.post({"query": "{ chainCases { name finding { " + fields + " } } }"})["data"]
        fixtures = phase4.chain_cases()
        self.assertEqual([row["name"] for row in cases["chainCases"]], list(fixtures))
        query = "query Trace($d:ChainInput!){traceChain(document:$d){" + fields + "}}"
        for row in cases["chainCases"]:
            with self.subTest(case=row["name"]):
                doc = fixtures[row["name"]]
                actual = self.post({"query": query, "variables": {"d": doc}})["data"]["traceChain"]
                expected = chains.trace(doc)
                expected["path"] = [
                    {key: item.get(key) for key in ("id", "kind", "parent", "at")}
                    for item in expected["path"]
                ]
                self.assertEqual(actual, expected)
                self.assertEqual(actual, row["finding"])
        self.assertFalse(self.db.exists())

    def test_opt_in_mutation_uses_project_and_guards_versions(self):
        folder = self.db.parent / "demo"
        gx = Vitryc.init(folder)
        self.server = SimpleNamespace(
            server_port=8765, workspace=sdk.open_project(folder), allow_ingest=False
        )
        trace = json.loads((folder / "trace.json").read_text())
        query = """mutation Save($trace: TraceInput!, $version: Int!) {
            ingest(contract:"publish-v1",trace:$trace,expectedVersion:$version){ run version created }
        }"""
        variables = {"trace": trace, "version": 0}
        payload = {"query": query, "variables": variables}
        self.assertNotIn("type Mutation", self.request("/schema.graphql"))
        self.assertIn("errors", self.post(payload))
        self.assertEqual(gx.runs(), [])
        self.server.allow_ingest = True
        self.assertIn("type Mutation", self.request("/schema.graphql"))
        meta = self.post({"query": "{__schema{mutationType{name}}}"})
        self.assertEqual(meta["data"]["__schema"]["mutationType"]["name"], "Mutation")
        self.assertEqual(
            self.post(payload)["data"]["ingest"],
            {"run": "release-42", "version": 1, "created": True},
        )
        self.assertEqual(self.post(payload)["errors"][0]["extensions"]["code"], "VERSION_CONFLICT")
        variables["version"] = 1
        self.assertFalse(self.post(payload)["data"]["ingest"]["created"])
        self.assertEqual(gx.replay("release-42", version=1, at=20, known=25)["status"], "clear")
        self.assertEqual(
            self.post(
                {
                    "query": '{snapshot(run:"release-42",version:1,target:"publish",at:20,known:30){status}}'
                }
            )["data"]["snapshot"]["status"],
            "violation",
        )
        self.assertFalse(self.db.exists())
        self.server.allow_ingest = False
        self.assertIn("errors", self.post(payload))

    def test_readiness_read_only_and_latest_investigations(self):
        self.server = SimpleNamespace(server_port=8765, read_only=True, allow_ingest=True)
        self.assertIn("Investigations", self.request("/operations"))
        state = json.loads(self.request("/readyz"))
        self.assertTrue(state["ready"])
        self.assertTrue(state["read_only"])
        self.assertFalse(state["graphql_ingest"])
        self.assertNotIn("type Mutation", self.request("/schema.graphql"))
        self.post(phase5.contract_demo(), path="/save", expected=403)
        self.assertFalse(self.db.exists())
        doc = phase5.contract_demo()
        archive.save({**doc, "events": []})
        archive.save(doc)
        rows = self.post({"offset": 0}, path="/investigations")["items"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["version"], rows[0]["status"]), (2, "violation"))
        self.assertNotIn("events", rows[0])
        self.db.write_bytes(b"bad database")
        self.assertEqual(json.loads(self.request("/readyz", expected=503))["journal"], "error")
        self.assertEqual(json.loads(self.request("/livez")), {"live": True})

    def test_opt_in_otlp_redelivery_and_partial_batches(self):
        span = {
            "traceId": "a" * 32,
            "spanId": "b" * 16,
            "startTimeUnixNano": "1000000",
            "endTimeUnixNano": "2000000",
            "status": {"code": 1},
            "attributes": [{"key": "discard-me"}],
        }
        spans = [span]
        body = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
        path = "/v1/traces"
        self.request(path, body, 404)
        self.server = SimpleNamespace(server_port=8765, allow_otlp=True)
        with patch("vitryc.integrations.otel.time.time_ns", return_value=10_000_000):
            self.assertEqual(self.post(body, path), {})
            self.assertEqual(self.post(body, path), {})
            spans.append({**span, "spanId": "c" * 16, "parentSpanId": span["spanId"]})
            self.request(path, body, 503)
        with patch("vitryc.integrations.otel.time.time_ns", return_value=11_000_000):
            self.assertEqual(self.post(body, path), {})
        self.assertEqual(len(archive.catalog()), 2)
        doc = archive.load("otel:" + span["traceId"], 2)
        self.assertEqual([item["seen"] for item in doc["events"]], [10, 11])
        self.assertNotIn("discard-me", json.dumps(doc))
        spans[1]["status"] = {"code": 2}
        self.request(path, body, 400)
        spans[1]["traceId"] = "e" * 32
        spans.reverse()
        spans[1]["status"] = {"code": 2}
        self.request(path, body, 400)
        self.assertEqual(len(archive.catalog()), 2)
        spans[1]["status"] = {"code": 1}
        self.assertEqual(self.post(body, path), {})
        self.assertEqual(len(archive.catalog()), 3)

    def test_trust_preview_is_read_only_and_explicitly_fictional(self):
        self.assertIn("Trust playback", self.request("/trust"))
        catalog = json.loads(self.request("/trust-decisions"))
        self.assertEqual(catalog["source"], "demo")
        did = catalog["items"][0]["decision_id"]
        view = self.post({"decision_id": did}, path="/trust-replay")
        self.assertFalse(view["reproduced"])
        self.assertEqual(view["decision"], "permit")
        self.assertEqual(
            [r["status"] for r in view["frames"]], ["unknown", "unknown", "clear", "violation"]
        )
        self.post({"decision_id": did, "directory": "/tmp"}, path="/trust-replay", expected=400)
        self.assertFalse(self.db.exists())

    def test_draft_is_never_an_installed_contract(self):
        self.assertIn("Contract builder", self.request("/builder"))
        initial = json.loads(self.request("/starter"))
        spec = initial["contracts"]["publish-v1"]
        payload = {
            **spec,
            "id": "trial-v2",
            "trace": initial["trace"],
            "at": 20,
            "known": 25,
            "requirements": [dict(id=key, **row) for key, row in spec["requirements"].items()],
        }
        preview = self.post(payload, path="/draft")
        self.assertTrue(preview["draft"])
        self.assertEqual(preview["finding"]["status"], "clear")
        self.assertEqual(preview["registry"], {"trial-v2": spec})
        payload["known"] = 30
        self.assertEqual(self.post(payload, path="/draft")["finding"]["status"], "violation")
        self.assertNotIn("trial-v2", [c["id"] for c in json.loads(self.request("/contracts"))])
        self.post({**payload, "id": "refund-v1"}, path="/draft", expected=400)
        payload["requirements"].append(payload["requirements"][0])
        self.post(payload, path="/draft", expected=400)
        self.assertFalse(self.db.exists())

    def test_local_roles_review_without_rewriting_finding(self):
        import base64
        from lab.dashboard import access

        folder = self.db.parent / "accounts"
        access.create(folder, ["kim:viewer", "jo:reviewer", "op:operator"])
        self.server = SimpleNamespace(
            server_port=8765, users=access.load(folder / "accounts.json"), allow_ingest=True
        )
        self.request("/operations", expected=401)

        def login(name):
            password = (folder / (name + ".password")).read_text().strip()
            self.auth = {
                "Authorization": "Basic "
                + base64.b64encode((name + ":" + password).encode()).decode()
            }

        login("op")
        doc = phase5.contract_demo()
        self.post(doc, path="/save")
        ref = {"run": doc["run"], "version": 1}
        note = {**ref, "reviewer": "op", "note": "Reconcile approval", "disposition": "escalate"}
        login("jo")
        self.post(doc, path="/save", expected=403)
        self.assertNotIn("type Mutation", self.request("/schema.graphql"))
        self.assertEqual(self.post(note, path="/reviews")["reviewer"], "jo")
        login("kim")
        self.post(note, path="/reviews", expected=403)
        export = self.post(ref, path="/review-export")
        self.assertEqual(export["reviews"][0]["reviewer"], "jo")
        self.assertEqual(export["finding"]["status"], "violation")

    def test_documented_operations(self):
        from graphql import build_schema, parse, validate
        from lab.dashboard.schema import sdl

        guide = Path("lab/docs/Contracts-and-GraphQL.md").read_text(encoding="utf-8")
        queries = re.findall(r"```graphql\n(.*?)\n```", guide, re.S)
        read, write = build_schema(sdl()), build_schema(sdl(True))
        for query in queries:
            self.assertFalse(validate(write, parse(query)), query)
            if not query.startswith("mutation"):
                self.assertFalse(validate(read, parse(query)), query)
        self.assertIsNone(read.mutation_type)
        (save,) = [q for q in queries if q.startswith("mutation Save")]
        (review,) = [q for q in queries if q.startswith("query Review")]
        project = self.db.parent / "guide"
        Vitryc.init(project)
        self.server = SimpleNamespace(
            server_port=8765, workspace=sdk.open_project(project), allow_ingest=True
        )
        variables = {"trace": json.loads((project / "trace.json").read_text()), "version": 0}
        saved = self.post({"query": save, "variables": variables})
        self.assertEqual(
            saved["data"]["ingest"], {"run": "release-42", "version": 1, "created": True}
        )
        result = self.post({"query": review})["data"]
        self.assertEqual(result["snapshot"]["status"], "violation")
        self.assertEqual(
            result["compare"], {"before": "clear", "after": "violation", "revised": ["publish"]}
        )

    def test_errors_do_not_adjudicate(self):
        for query in [
            "{demo{noSuchField}}",
            "{demo(known:-1){status}}",
            "{demo(known:true){status}}",
            "{demo(known:1.5){status}}",
        ]:
            self.assertIn("errors", self.post({"query": query}, expected=400))
        r = self.post(
            {
                "query": '{verify(contract:"bogus",trace:{run:"x",model:"m",events:[]},at:1,known:1){status}}'
            }
        )
        self.assertIsNone(r["data"])
        self.assertEqual(r["errors"][0]["extensions"]["code"], "INVALID_INPUT")
        self.assertFalse(self.db.exists())
