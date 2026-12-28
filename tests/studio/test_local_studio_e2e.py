"""End-to-end HTTP tests for zero-Docker SQLite LocalStore, GraphQL SDL docs, and DevTools Fork & Replay."""

import json
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from vitryc.capture import observe
from vitryc.execution import ExecutionStore
from src.studio.api.devtools import seed_devtools_runs
from src.studio.api.local_store import LocalStore
from src.studio.api.server import Server


def _http(
    base_url: str,
    method: str,
    path: str,
    token: str,
    body: dict | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    headers = {"Authorization": f"Bearer {token}", "Origin": base_url}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = Request(f"{base_url}{path}", method=method, headers=headers, data=data)
    try:
        with urlopen(req, timeout=5) as resp:
            return resp.status, resp.read(), dict(resp.headers.items())
    except HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers.items())


class LocalStudioE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.store = LocalStore(":memory:")
        cls.store.install()
        cls.project, cls.token = cls.store.create_owned("Vitro", "DevTools")
        cls.executions = ExecutionStore(":memory:")
        cls.orig_id, cls.fork_id = seed_devtools_runs(cls.executions)
        cls.server = Server(cls.store, {}, port=0, executions=cls.executions)
        cls.thread = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05})
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def test_cases_reviews_and_graphql_embedded_docs_over_http(self) -> None:
        base = self.server.url
        prefix = f"/api/projects/{self.project}"

        code, raw, _ = _http(base, "GET", "/api/me", self.token)
        self.assertEqual(code, 200)
        me = json.loads(raw)
        self.assertEqual(me["actor"], "local-owner")
        self.assertIn("electric", me)

        # Ingest capture + add review + verify idempotency
        with observe("e2e-run-1", source="devtools") as run:
            with run.span("tool-a", kind="tool"):
                pass
        code, raw, _ = _http(base, "POST", f"{prefix}/captures", self.token, run.export())
        self.assertEqual(code, 200)
        receipt = json.loads(raw)

        sub_id = str(uuid4())
        review_body = {
            "pin": receipt["pin"],
            "submission": sub_id,
            "expected_version": 0,
            "disposition": "escalate",
            "note": "Checked locally in SQLite Studio",
            "before": None,
            "after": None,
        }
        code1, raw1, _ = _http(base, "POST", f"{prefix}/cases/{receipt['id']}/reviews", self.token, review_body)
        code2, raw2, _ = _http(base, "POST", f"{prefix}/cases/{receipt['id']}/reviews", self.token, review_body)
        self.assertEqual(code1, 200)
        self.assertEqual(code2, 200)
        self.assertEqual(json.loads(raw1), {"version": 1})
        self.assertEqual(json.loads(raw2), {"version": 1})

        # Fetch embedded documented GraphQL SDL
        code, raw, headers = _http(base, "GET", f"{prefix}/graphql/schema", self.token)
        self.assertEqual(code, 200)
        self.assertIn("text/plain", headers.get("Content-Type", ""))
        sdl = raw.decode("utf-8")
        self.assertIn('"""Recorded DevTools agent executions', sdl)

        # Query DevTools runs over GraphQL
        code, raw, _ = _http(
            base,
            "POST",
            f"{prefix}/graphql",
            self.token,
            {"query": "{ runs { id name status evidence_status } }"},
        )
        self.assertEqual(code, 200)
        gql = json.loads(raw)
        self.assertGreaterEqual(len(gql["data"]["runs"]), 2)

    def test_devtools_runs_interactive_fork_and_compare_over_http(self) -> None:
        base = self.server.url
        prefix = f"/api/projects/{self.project}"

        code, raw, _ = _http(base, "GET", f"{prefix}/runs", self.token)
        self.assertEqual(code, 200)
        runs = json.loads(raw)["runs"]
        self.assertGreaterEqual(len(runs), 2)

        code, raw, _ = _http(base, "GET", f"{prefix}/runs/{self.orig_id}", self.token)
        self.assertEqual(code, 200)
        orig = json.loads(raw)
        self.assertEqual(orig["decision"], "rejected")
        self.assertEqual(orig["spans"][0]["name"], "db_lookup")

        # Fork from retrieve_policy with new policy excerpt; upstream db_lookup replays from cassette
        code, raw, _ = _http(
            base,
            "POST",
            f"{prefix}/runs/{self.orig_id}/fork",
            self.token,
            {
                "from_span": "retrieve_policy",
                "overrides": {
                    "retrieve_policy": {
                        "output": {"source": "policy-v4.md", "excerpt": "Allow up to 5000 cents"}
                    }
                },
                "decision": "approved",
                "evidence_status": "clear",
            },
        )
        self.assertEqual(code, 200)
        fork_resp = json.loads(raw)
        new_run = fork_resp["run"]
        self.assertEqual(new_run["parent_run_id"], self.orig_id)
        self.assertEqual(new_run["spans"][0]["status"], "replayed")
        self.assertTrue(new_run["spans"][1]["overridden"])
        self.assertEqual(fork_resp["comparison"]["replayed_steps"], 1)
        self.assertEqual(
            fork_resp["comparison"]["summary"]["decision"],
            {"original": "rejected", "experiment": "approved"},
        )

        # Compare endpoint works cleanly
        code, raw, _ = _http(
            base,
            "GET",
            f"{prefix}/compare?original={self.orig_id}&experiment={new_run['id']}",
            self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["summary"]["evidence"], {"original": "violation", "experiment": "clear"})

    def test_graphql_fork_run_compare_and_electric_status_end_to_end(self) -> None:
        base = self.server.url
        gql_url = f"/api/projects/{self.project}/graphql"

        # Query electricStatus via GraphQL
        code, raw, _ = _http(
            base, "POST", gql_url, self.token, {"query": "{ electricStatus { enabled tables } }"}
        )
        self.assertEqual(code, 200)
        self.assertIn("runs", json.loads(raw)["data"]["electricStatus"]["tables"])

        # Execute forkRun mutation via GraphQL
        mutation = """
        mutation Fork($runId: ID!, $input: ForkRunInput!) {
          forkRun(runId: $runId, input: $input) {
            run { id parent_run_id status evidence_status decisionJson spans { name status overridden } }
            comparison { replayed_steps diverged_steps summaryJson }
          }
        }
        """
        code, raw, _ = _http(
            base,
            "POST",
            gql_url,
            self.token,
            {
                "query": mutation,
                "variables": {
                    "runId": self.orig_id,
                    "input": {
                        "fromSpan": "retrieve_policy",
                        "overridesJson": json.dumps(
                            {"retrieve_policy": {"output": {"excerpt": "Allow up to 5000c"}}}
                        ),
                        "allowSideEffects": False,
                        "decisionJson": json.dumps("approved"),
                        "evidenceStatus": "clear",
                    },
                },
            },
        )
        self.assertEqual(code, 200)
        res = json.loads(raw)["data"]["forkRun"]
        self.assertEqual(res["run"]["parent_run_id"], self.orig_id)
        self.assertEqual(res["run"]["spans"][0]["status"], "replayed")
        self.assertTrue(res["run"]["spans"][1]["overridden"])
        self.assertEqual(res["comparison"]["replayed_steps"], 1)
        summary = json.loads(res["comparison"]["summaryJson"])
        self.assertEqual(summary["decision"], {"original": "rejected", "experiment": "approved"})

        # Verify compareRuns via GraphQL
        code, raw, _ = _http(
            base,
            "POST",
            gql_url,
            self.token,
            {
                "query": "query Cmp($o: ID!, $e: ID!) { compareRuns(original: $o, experiment: $e) { replayed_steps summaryJson } }",
                "variables": {"o": self.orig_id, "e": res["run"]["id"]},
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["data"]["compareRuns"]["replayed_steps"], 1)
