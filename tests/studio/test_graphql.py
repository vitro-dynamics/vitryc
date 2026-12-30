"""Project-scoped GraphQL through Studio's real HTTP and managed Postgres boundaries."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from vitryc.capture import observe
from vitryc.settings import Settings, Studio
from src.studio.api.cluster import database
from src.studio.api.server import Server
from src.studio.api.store import Store

OVERVIEW = "{ overview { revision items { id title version } } }"
SUBMIT = "mutation Send($c: CaptureInput!) { submitCapture(input: $c) { id pin } }"


class GraphQL(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.store = Store(cls.enterClassContext(database(root / "postgres", create=True)))
        cls.store.install()
        server = cls.enterClassContext(Server(cls.store, {}))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        cls.api = cls.enterClassContext(httpx.Client(base_url=server.url, trust_env=False))

    def setUp(self) -> None:
        self.project, self.token = self.store.create_owned("Private", str(uuid4()))
        self.owner = {"Authorization": "Bearer " + self.token}
        self.base = f"/api/projects/{self.project}"
        self.url = self.base + "/graphql"
        with observe("run-1", source="test") as run:
            with run.span("fetch", kind="tool"):
                pass
        self.capture = run.export()
        self.submit = {"query": SUBMIT, "operationName": "Send", "variables": {"c": self.capture}}

    def issue(self, role: str) -> dict[str, str]:
        return {"Authorization": "Bearer " + self.store.issue(self.project, role, role)}

    def test_operator_settings_reach_only_the_intended_boundaries(self):
        settings = Settings(
            studio=Studio(seed_examples=False, cases_per_project=1, poll_ms=9200),
            starters=("payment-review",),
        )
        server = self.enterContext(Server(Store(self.store.dsn, settings), {}))
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        client = self.enterContext(
            httpx.Client(base_url=server.url, headers=self.owner, trust_env=False)
        )
        public = client.get("/api/me").json()["settings"]
        self.assertEqual(
            public, {"starters": ["payment-review"], "pollMs": 9200, "requestTimeoutMs": 30000}
        )
        self.assertEqual(client.get(self.base + "/template").json()["starter"], "payment-review")
        self.assertEqual(client.post(self.url, json=self.submit).status_code, 200)
        self.capture["run"] = "another"
        self.assertEqual(client.post(self.url, json=self.submit).status_code, 409)

    def test_round_trip_and_rest_parity(self) -> None:
        writer = self.issue("writer")
        result = self.api.post(self.url, headers=writer, json=self.submit)
        self.assertEqual(result.status_code, 200)
        receipt = result.json()["data"]["submitCapture"]
        self.assertEqual(
            self.api.post(self.url, headers=self.owner, json=self.submit).json(), result.json()
        )
        rest = self.api.post(self.base + "/captures", headers=writer, json=self.capture)
        self.assertEqual(rest.json(), receipt)
        viewer = self.issue("viewer")
        response = self.api.post(self.url, headers=viewer, json={"query": OVERVIEW})
        item = {"id": receipt["id"], "title": "run-1", "version": 0}
        self.assertEqual(response.json(), {"data": {"overview": {"revision": 1, "items": [item]}}})
        reviewer = self.issue("reviewer")
        case = self.base + "/cases/" + receipt["id"]
        note = dict(
            pin=receipt["pin"],
            submission=str(uuid4()),
            expected_version=0,
            disposition="resolved",
            note="private text",
            before=None,
            after=None,
        )
        self.assertEqual(
            self.api.post(case + "/reviews", headers=reviewer, json=note).status_code, 200
        )
        request = {
            "query": """query Find($id: ID!) {
                found: case(id: $id) { pin item { version } reviews { actor disposition } }
            }""",
            "variables": {"id": receipt["id"]},
        }
        response = self.api.post(self.url, headers=reviewer, json=request)
        self.assertEqual(
            response.json()["data"]["found"],
            {
                "pin": receipt["pin"],
                "item": {"version": 1},
                "reviews": [{"actor": "reviewer", "disposition": "resolved"}],
            },
        )
        other, _ = self.store.create_owned("Other", "Other", owner_token=self.token)
        elsewhere = f"/api/projects/{other}/graphql"
        self.assertEqual(
            self.api.post(elsewhere, headers=self.owner, json=request).status_code, 404
        )
        self.assertEqual(self.api.post(elsewhere, headers=viewer, json=request).status_code, 403)
        self.capture["duration_ms"] += 1
        self.assertEqual(self.api.post(self.url, headers=writer, json=self.submit).status_code, 409)

    def test_http_and_roles(self) -> None:
        query = {"query": OVERVIEW}
        self.assertEqual(self.api.get(self.url, headers=self.owner).status_code, 404)
        self.assertEqual(self.api.post(self.url, json=query).status_code, 401)
        foreign = {**self.owner, "Origin": "https://not-studio.invalid"}
        self.assertEqual(self.api.post(self.url, headers=foreign, json=query).status_code, 403)
        for role in ("viewer", "reviewer"):
            response = self.api.post(self.url, headers=self.issue(role), json=self.submit)
            self.assertEqual(response.status_code, 403)
        writer = self.issue("writer")
        self.assertEqual(self.api.post(self.url, headers=writer, json=query).status_code, 403)
        self.store.revoke(self.project, "writer")
        self.assertEqual(self.api.post(self.url, headers=writer, json=self.submit).status_code, 401)

    def test_playback_uses_server_rules_and_is_owner_only(self) -> None:
        template = self.api.get(self.base + "/template", headers=self.owner).json()
        query = "mutation($raw:String!) { save: submitPlayback(requestJson:$raw) { id pin } }"
        body = {"query": query, "variables": {"raw": json.dumps(template)}}
        self.assertEqual(
            self.api.post(self.url, headers=self.issue("writer"), json=body).status_code, 403
        )
        receipt = self.api.post(self.url, headers=self.owner, json=body).json()["data"]["save"]
        rest = self.api.post(self.base + "/playbacks", headers=self.owner, json=template)
        self.assertEqual(rest.json(), receipt)
        case = self.store.detail(self.token, self.project, receipt["id"])
        self.assertEqual(case["item"]["status"], "violation")
        body["variables"]["raw"] = json.dumps({**template, "policies": {}})
        self.assertEqual(self.api.post(self.url, headers=self.owner, json=body).status_code, 400)

    def test_resolver_errors_are_private(self) -> None:
        with patch.object(Store, "overview", side_effect=Exception("secret storage details")):
            response = self.api.post(self.url, headers=self.owner, json={"query": OVERVIEW})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret", response.text)

    def test_bounded_validation_and_redaction(self) -> None:
        for payload in (
            {"query": "{ overview {"},
            {"query": "{ overview { secret } }"},
            {"query": "{ __schema { queryType { name } } }"},
            {"query": "{ overview { ...Fields } } fragment Fields on Overview { revision }"},
            {"query": "{ overview { items { id } more: items { id } } }"},
            {"query": "{ overview { items { id { secret } } } }"},
            {"query": "{ overview { " + "revision " * 260 + " } }"},
            {**self.submit, "operationName": "Wrong"},
            {**self.submit, "query": SUBMIT + " query Read " + OVERVIEW},
            {**self.submit, "query": SUBMIT.replace("id pin", "id secret")},
            {
                **self.submit,
                "query": SUBMIT.replace(
                    "{ submitCapture", "{ a: submitCapture(input:$c) { id } submitCapture"
                ),
            },
            {**self.submit, "variables": {"c": {**self.capture, "status": "secret"}}},
            {**self.submit, "variables": {"c": {**self.capture, "content": "secret"}}},
        ):
            response = self.api.post(self.url, headers=self.owner, json=payload)
            self.assertEqual(response.status_code, 200)
            self.assertIn("errors", response.json())
            self.assertNotIn("secret", response.text)
        self.capture["run"] = "secret spaces"
        response = self.api.post(self.url, headers=self.owner, json=self.submit)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("secret", response.text)
        for payload, code in (
            ([], 400),
            ({"query": "x" * 8193}, 400),
            ({"query": "x" * (256 * 1024)}, 413),
        ):
            self.assertEqual(
                self.api.post(self.url, headers=self.owner, json=payload).status_code, code
            )
        self.assertEqual(
            self.api.get(self.base + "/revision", headers=self.owner).json(), {"revision": 0}
        )
