"""End-to-end HTTP tests for zero-Docker SQLite LocalStore, GraphQL SDL docs, and DevTools Fork & Replay."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from itertools import chain
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from src.engine.sdk import verify_replay_live as check_replay_live
from src.engine.sdk import verify_replay_math as check_replay_math
from vitryc.capture import observe
from vitryc.execution import ExecutionStore, RunnerRegistry, fork_run, tool, trace
from src.studio.api.devtools import fork_stored_run, seed_devtools_runs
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


class ReleaseDemoTests(unittest.TestCase):
    def test_dev_seeds_bound_recording_and_reloads_edited_copy(self):
        import io
        import sys
        from vitryc.commands import cli
        from src.studio.api import app

        def inspect(server, **kwargs):
            self.assertEqual(server.server_address[0], "127.0.0.1")
            self.assertEqual(server.runner_owner[0], server.experiments.project)
            store = server.executions
            row, = store.list_runs()
            root = store.get_run(row["id"])
            self.assertEqual(root.metadata["question"], server.experiments.question.binding())
            self.assertEqual((root.decision, root.evidence_status), ("promote", "violation"))
            request = {"from_span": "published_build", "overrides": {}}
            with self.assertRaisesRegex(ValueError, "guarded"):
                fork_stored_run(store, root.id, {**request, "allow_side_effects": True}, runners=server.runners)
            agent, = folder.glob("release.*/registry_agent.py")
            agent.write_text(agent.read_text().replace("history[0]", "history[-1]"))
            trial = fork_stored_run(store, root.id, request, runners=server.runners)["run"]
            self.assertEqual((trial["mode"], trial["decision"], trial["evidence_status"]),
                             ("reexecution", "hold", "clear"))
            self.assertEqual(store.get_run(root.id).decision, "promote")

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = ["vitryc", "dev", "--port", "0", "--db", str(folder / "fresh.sqlite3")]
            with (
                patch.dict(os.environ, {"VITRYC_STUDIO_BIND": "127.0.0.1", "VITRYC_STUDIO_DSN": "",
                                        "VITRYC_EXPERIMENT_FILE": "", "VITRYC_HIDE_OWNER_TOKEN": "1"}),
                patch.object(sys, "argv", args), patch.object(sys, "path", sys.path.copy()),
                patch.object(sys, "stdout", new_callable=io.StringIO) as output,
                patch.object(os, "umask"), patch.object(app, "assets", return_value={}),
                patch.object(Server, "serve_forever", inspect),
            ):
                self.assertEqual(cli.main(), 0)
                self.assertIn('"build-99"', output.getvalue())
                self.assertNotIn("127.0.0.1:0", output.getvalue())

    def test_container_demo_uses_external_runner_profile(self):
        from contextlib import nullcontext
        from src.studio.api import app

        env = {"VITRYC_STUDIO_BIND": "0.0.0.0", "VITRYC_STUDIO_DSN": "test-postgres",
               "VITRYC_RUNNER_CONTAINER": "1", "VITRYC_EXPERIMENT_FILE": ""}
        with (
            TemporaryDirectory() as tmp, patch.dict(os.environ, env), patch.object(os, "umask"),
            patch.object(app, "connect", return_value=nullcontext(LocalStore(":memory:"))) as connect,
            patch.object(app, "assets", return_value={}), patch.object(app, "serve") as serve,
        ):
            root = Path(tmp)
            agent = Path(__file__).resolve().parents[2] / "examples"
            self.assertEqual(app.main([
                "--home", str(root), "start", "--external", "--release-demo", str(agent),
                "--db", str(root / "fresh.sqlite3"),
            ]), 0)
            self.assertTrue(connect.call_args.kwargs["external"])
            self.assertEqual(serve.call_args.args[1], app.Profile.load(root / "runner"))
            self.assertEqual(serve.call_args.kwargs["runners"].names(), ["release-check"])

    def test_container_flag_without_postgres_does_not_enable_remote_runner(self):
        import io
        from src.studio.api import app

        with (
            patch.dict(os.environ, {"VITRYC_STUDIO_BIND": "0.0.0.0", "VITRYC_STUDIO_DSN": "",
                                    "VITRYC_RUNNER_CONTAINER": "1"}),
            patch.object(os, "umask"), patch("sys.stderr", new_callable=io.StringIO) as error,
            self.assertRaises(SystemExit),
        ):
            app.main(["start", "--release-demo", "examples", "--db", "new.sqlite3"])
        self.assertIn("loopback", error.getvalue())


class LocalStudioE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.store = LocalStore(":memory:")
        cls.store.install()
        cls.project, cls.token = cls.store.create_owned("Vitro", "DevTools")
        cls.executions = ExecutionStore(":memory:")
        cls.addClassCleanup(cls.executions.close)
        cls.orig_id, cls.fork_id = seed_devtools_runs(cls.executions)
        cls.server = Server(cls.store, {}, port=0, executions=cls.executions)
        cls.thread = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05})
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def test_bound_experiments_roles_control_and_portable_support(self):
        from examples import registry_agent
        from src.studio.api.experiments import Experiments

        executions = ExecutionStore(":memory:")
        self.addCleanup(executions.close)
        registry_agent.record(executions)
        root = executions.get_run(executions.list_runs()[0]["id"])
        runners = RunnerRegistry()
        runners.register(root.name, registry_agent.run)
        lab = Experiments.configured(self.project)
        self.assertEqual(lab.fields(str(uuid4()), executions, runners), {})
        with Server(self.store, {}, 0, executions=executions, runners=runners, experiments=lab) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            worker.start()
            try:
                def post(query, token=self.token, **variables):
                    code, body, _ = _http(
                        server.url, "POST", f"/api/projects/{self.project}/graphql", token,
                        {"query": query, "variables": variables},
                    )
                    return code, json.loads(body)

                viewer = self.store.issue(self.project, "observer", "viewer")
                query = """mutation($id:ID!,$span:ID!,$model:String!) {
                    modelMatrix(runId:$id,spanId:$span,models:[$model],repeats:1,at:20,known:30) {
                        stopped trials { run control reported excluded }
                        comparison { runs { decision support changed { decision support path } } }
                    }
                }"""
                args = {"id": root.id, "span": root.spans[2].id}
                self.assertEqual(post(query, viewer, **args, model="fixture/hold")[0], 403)
                self.assertEqual(post(query, **args, model="unconfigured")[0], 400)
                self.assertEqual(len(executions.list_runs()), 1)
                code, body = post(query, **args, model="fixture/hold")
                self.assertEqual(code, 200, body)
                matrix = body["data"]["modelMatrix"]
                self.assertFalse(matrix["stopped"])
                self.assertEqual(matrix["comparison"]["runs"][-1]["changed"],
                                 {"decision": True, "support": True, "path": True})
                key = matrix["trials"][-1]["run"]
                code, body = post("""mutation($id:ID!, $key:ID!) {
                    issueReceipt(runId:$id, branches:[$key], at:20, known:30) { canonical pin }
                }""", id=root.id, key=key)
                self.assertEqual(code, 200, body)
                issued = body["data"]["issueReceipt"]
                verify = """query($canonical:String!, $pin:String!, $known:Int!) {
                    verifyReceipt(canonical:$canonical,pin:$pin,at:20,known:$known) {
                        observations { support }
                    }
                }"""
                self.assertEqual(post(verify, viewer, known=25, **issued)[0], 400)
                code, body = post(verify, viewer, known=30, **issued)
                self.assertEqual(code, 200, body)
                observations = body["data"]["verifyReceipt"]["observations"]
                self.assertEqual([o["support"] for o in observations], ["contradicted", "supported"])
            finally:
                server.shutdown()
                worker.join()

    def test_experiment_fields_outside_the_bound_project_are_not_found(self) -> None:
        from src.studio.api.experiments import Experiments

        other, _ = self.store.create_owned("Vitro", "Secondary", owner_token=self.token)
        viewer = self.store.issue(other, "observer", "viewer")
        lab = Experiments.configured(self.project)
        clocks = "at:20, known:30"
        required = (
            f'mutation {{ modelMatrix(runId:"x", spanId:"y", models:["z"], {clocks}) {{ planned }} }}',
            f'mutation {{ localize(runId:"x", candidates:[], {clocks}) {{ status }} }}',
            f'mutation {{ issueReceipt(runId:"x", branches:[], {clocks}) {{ pin }} }}',
            f'{{ verifyReceipt(canonical:"x", pin:"y", {clocks}) {{ reference_status }} }}',
        )
        nullable = '{ differential(runId:"x") { runnable } }'
        # A second project, no execution store, and no experiment configured at all.
        for project, executions, experiments in (
            (other, self.executions, lab),
            (self.project, None, lab),
            (self.project, self.executions, None),
        ):
            with Server(self.store, {}, 0, executions=executions, experiments=experiments) as server:
                worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
                worker.start()
                try:
                    def post(query, token=self.token):
                        code, body, _ = _http(
                            server.url, "POST", f"/api/projects/{project}/graphql", token, {"query": query}
                        )
                        return code, json.loads(body)

                    for query in required:
                        with self.subTest(query, bound=project == self.project):
                            self.assertEqual(post(query), (404, {"error": "Not found in this project"}))
                            if project == other and query.startswith("mutation"):
                                self.assertEqual(post(query, viewer)[0], 403)
                    self.assertEqual(post(nullable), (200, {"data": {"differential": None}}))
                    if project == other:
                        self.assertEqual(post("{ runs { id } }"), (200, {"data": {"runs": []}}))
                        query = f'{{ run(id:"{self.orig_id}") {{ id recordReview {{ state }} }} }}'
                        self.assertEqual(post(query)[0], 404)
                        url = f"/api/projects/{other}/runs/{self.orig_id}"
                        self.assertEqual(_http(server.url, "GET", url, viewer)[0], 404)
                        self.assertEqual(_http(server.url, "POST", url + "/fork", viewer, {})[0], 403)
                        self.assertEqual(_http(server.url, "POST", url + "/fork", self.token, {})[0], 404)
                finally:
                    server.shutdown()
                    worker.join()

    def test_ci_pair_requires_both_events_and_one_unambiguous_completed_result_each(self):
        from contextlib import closing
        from src.studio.api.record_review import ReviewDirectory
        from src.studio.ci_review import record_pair

        head = "a" * 40
        push = dict(repository={"full_name": "fictional/shop"}, id=2, workflow_id=15,
                    head_sha=head, created_at="2026-01-01T00:00:00Z", event="push",
                    run_attempt=1, status="completed", conclusion="success")
        pr = dict(push, event="pull_request", id=3, run_attempt=2)
        with TemporaryDirectory() as tmp:
            def check(rows, proposal="passed", total=None):
                payload = dict(total_count=len(rows) if total is None else total, workflow_runs=rows)
                return record_pair(Path(tmp), "fictional/shop", head, 15, 1767225700, payload, proposal)

            self.assertEqual(check([pr, push])["verdict"], "passed")
            failed = [push, dict(pr, conclusion="failure")]
            self.assertEqual(check(failed)["reason"], "contradicted")
            self.assertEqual(check(failed, "failed")["verdict"], "failed")
            self.assertEqual(check(failed, "unknown")["reason"], "abstained")
            root = Path(tmp)
            reviews = ReviewDirectory(root / "reviews")
            wrong = dict(pr, head_sha="b" * 40)
            for rows, total, coverage in [
                ([], 0, "missing_run"),
                ([push], 1, "missing_run"),
                ([push, pr], 3, "incomplete_listing"),
                ([push, pr, dict(pr, id=4)], 3, "ambiguous_runs"),
                ([push, dict(pr, id=2)], 2, "ambiguous_runs"),
                ([push, dict(pr, event="push")], 2, "ambiguous_runs"),
                ([dict(push, event="schedule")], 1, "ambiguous_runs"),
                ([push, dict(pr, event="schedule")], 2, "ambiguous_runs"),
                ([wrong], 1, "identity_mismatch"),
                ([push, wrong], 2, "identity_mismatch"),
                ([push, push, wrong], 3, "identity_mismatch"),
                ([push, dict(pr, workflow_id=99)], 2, "identity_mismatch"),
                ([push, dict(pr, status="in_progress")], 2, "unresolved_run"),
                ([push, dict(pr, conclusion="cancelled")], 2, "unresolved_run"),
            ]:
                with self.subTest(coverage=coverage, total=total):
                    result = check(rows, total=total)
                    self.assertEqual(result["observation"]["coverage"], coverage)
                    self.assertEqual((result["reference"], result["verdict"]), ("unknown", "unknown"))
                    with closing(ExecutionStore(root / "runs.sqlite3")) as db:
                        run = db.get_run(result["recording"])
                    verified = reviews.lookup(run)
                    self.assertEqual(verified["coverage"], coverage)
                    self.assertIsNone(verified["fact"])
                    binding = json.loads(verified["canonical"])["binding"]
                    if coverage == "unresolved_run":
                        self.assertEqual((binding, verified["reason"]), ("eligible", "missing_field"))
                    else:
                        self.assertEqual((binding, verified["reason"]), ("unavailable", "unavailable"))
                        snapshot = json.loads((root / "reviews" / run.id / "snapshot.json").read_text())
                        self.assertIsNone(snapshot["record"])
                        self.assertEqual(snapshot["fields"], {})
                        for fake in ("complete", "unresolved_run", "arbitrary detail"):
                            run.spans[0].output["coverage"] = fake
                            altered = reviews.lookup(run)
                            self.assertIsNone(altered["coverage"])
                            self.assertEqual(altered["verdict"], "unknown")

            lone = check([dict(push, conclusion="failure", extra="not retained")])
            with closing(ExecutionStore(root / "runs.sqlite3")) as db:
                output = db.get_run(lone["recording"]).spans[0].output
            self.assertEqual(output["attempts"], [dict(event="push", run_id=2, attempt=1, result="failure")])
            self.assertEqual(check([wrong])["observation"]["attempts"], [])
            for rows in ([None], [dict(push, event=None)], [push, push, {}],
                         [wrong, dict(pr, status=[])], [dict(wrong, created_at="bad")],
                         [dict(pr, conclusion={})]):
                with self.subTest(rows=rows), self.assertRaises(ValueError):
                    check(rows, total=4)

    def test_ci_history_rejects_wrong_control_binding_or_coverage_even_when_withheld(self):
        from src.studio import ci_history as history

        head = "a" * 40
        push = dict(repository={"full_name": history.REPOSITORY}, id=2, workflow_id=history.WORKFLOW,
                    head_sha=head, created_at="2026-01-01T00:00:00Z", event="push",
                    run_attempt=1, status="completed", conclusion="success")
        listing = dict(total_count=2, workflow_runs=[push, dict(push, event="pull_request", id=3)])
        lookup = history.ReviewDirectory.lookup

        def changed(directory, run):
            result = lookup(directory, run)
            if result["revision"] != head:
                if drift == "coverage":
                    result["coverage"] = "missing_run"
                else:
                    result["canonical"] = json.dumps(dict(json.loads(result["canonical"]), binding="eligible"))
            return result

        with patch.object(history.ReviewDirectory, "lookup", changed):
            for drift in ("binding", "coverage"):
                with self.subTest(drift=drift), self.assertRaisesRegex(ValueError, "wrong_revision"):
                    history.replay(listing, {head}, known=1767225700)

    def test_ci_history_rejects_decisive_workflows_with_unresolved_jobs(self):
        from src.studio.ci_history import compare_jobs

        run = dict(id=7, run_attempt=1, head_sha="a" * 40, status="completed")
        product = dict(run_id=7, run_attempt=1, head_sha=run["head_sha"], id=1, name="product",
                       status="completed", conclusion="success")
        images = dict(product, id=2, name="images", status="in_progress", conclusion=None)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "7-1.json").write_text(json.dumps(dict(total_count=2, jobs=[product, images])))
            for conclusion in ("success", "failure"):
                with self.subTest(conclusion=conclusion), self.assertRaisesRegex(ValueError, "Unresolved job"):
                    compare_jobs([dict(run, conclusion=conclusion)], root)
            pending = dict(run, status="in_progress", conclusion=None)
            self.assertEqual(compare_jobs([pending], root)["unresolved"], 1)

    def test_ci_observation_matches_only_the_nominated_revision_and_attempt(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from src.studio.ci_review import record
        from src.studio.api.record_review import ReviewDirectory
        from vitryc import GitHubRun
        from vitryc.execution import ExecutionStore

        selector = GitHubRun("fictional/shop", "a" * 40, 15, 7342, 2, 1767225700)
        payload = dict(repository={"full_name": selector.repository}, head_sha=selector.head,
                       workflow_id=15, id=7342, run_attempt=2, created_at="2026-01-01T00:00:00Z",
                       status="completed", conclusion="success")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for change, expected in [
                ({}, "supported"), ({"conclusion": "failure"}, "contradicted"),
                ({"head_sha": "b" * 40}, "unavailable"), ({"run_attempt": 1}, "unavailable"),
                ({"conclusion": "cancelled"}, "missing_field"),
            ]:
                with self.subTest(change=change):
                    report = record(root, selector, dict(payload, **change))
                    self.assertEqual(report["reason"], expected)
                    runs = ExecutionStore(root / "runs.sqlite3")
                    try:
                        run = runs.get_run(report["recording"])
                        verified = ReviewDirectory(root / "reviews").lookup(run)
                        self.assertEqual(verified["reason"], expected)
                        self.assertEqual(verified["verdict"], "passed" if expected == "supported" else "unknown")
                    finally:
                        runs.close()

    def test_record_review_uses_host_files_not_recorded_finding(self) -> None:
        from examples.integrations.outcome_review import check
        from src.studio.api.experiments import Experiments
        from src.studio.api.record_review import ReviewDirectory

        executions = ExecutionStore(":memory:")
        self.addCleanup(executions.close)
        with trace("payment", store=executions) as session:
            session.step("read_gross", sum, fn_args=([1000],), effect="read")
            session.set_decision("paid")
            session.attach_evidence("clear", {"reason": "agent says so"})
        key = session.run.id
        files = check(session, "ledger", "net", 1000, 750, "paid", "short")
        lab = Experiments.configured(self.project)
        viewer = self.store.issue(self.project, "receipt-viewer", "viewer")
        reviewer = self.store.issue(self.project, "receipt-reviewer", "reviewer")
        with TemporaryDirectory() as tmp, Server(
            self.store, {}, 0, executions=executions, experiments=lab
        ) as server:
            lab.reviews = ReviewDirectory(Path(tmp))
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            worker.start()
            try:
                def review(token):
                    query = """query($id:ID!){ run(id:$id) {
                        recordReview { state reason verdict claim fact canonical }
                    } }"""
                    code, body, _ = _http(
                        server.url, "POST", f"/api/projects/{self.project}/graphql", token,
                        {"query": query, "variables": {"id": key}},
                    )
                    self.assertEqual(code, 200)
                    return json.loads(body)["data"]["run"]["recordReview"]

                self.assertIsNone(review(self.token))
                folder = Path(tmp) / key
                folder.mkdir()
                for name, data in files.items():
                    (folder / f"{name}.json").write_text(json.dumps(data))
                self.assertIsNone(review(viewer))
                finding = review(reviewer)
                self.assertEqual(finding["reason"], "contradicted")
                self.assertEqual((finding["claim"], finding["fact"]), ("1000", "750"))
                self.assertEqual(json.loads(finding["canonical"]), files["review"])
                # Editing only the source after review must invalidate the receipt.
                files["snapshot"]["fields"]["net"] = 1000
                (folder / "snapshot.json").write_text(json.dumps(files["snapshot"]))
                invalid = review(self.token)
                self.assertEqual(invalid["state"], "invalid")
                self.assertTrue(all(v is None for k, v in invalid.items() if k != "state"))
            finally:
                server.shutdown()
                worker.join()

    def test_the_largest_model_matrix_can_be_compared_and_issued(self) -> None:
        from examples import registry_agent
        from src.studio.api.experiments import Experiments

        @tool(kind="model", effect="read")
        def recommend(*, model, context):
            return {"model": model, "decision": "promote" if model.endswith("registry") else "hold"}

        executions = ExecutionStore(":memory:")
        self.addCleanup(executions.close)
        runners = RunnerRegistry()
        runners.register("release-check", registry_agent.run)
        models = [f"fixture/{n}" for n in range(8)]
        lab = Experiments(
            self.project, agent="release-check", starter="publish", positive="promote",
            negative="hold", at=20, known=30, models=models,
        )
        fields = lab.fields(self.project, executions, runners)
        # In this process only to keep 45 forks quick.
        quick = partial(fork_run, unsafe_in_process=True)
        with patch.object(registry_agent, "recommend", recommend), patch(
            "vitryc.sdk.experiments.fork_run", quick
        ):
            registry_agent.record(executions)
            root = executions.get_run(executions.list_runs()[0]["id"])
            matrix = fields["modelMatrix"](
                None, root.id, root.spans[2].id, models, repeats=5, at=20, known=30
            )
        self.assertEqual((matrix["stopped"], matrix["planned"]), (False, 45))
        branches = [t["run"] for t in matrix["trials"]]
        again = fields["differential"](None, root.id, branches=branches, at=20, known=30)
        self.assertEqual(again["runs"], matrix["comparison"]["runs"])
        clocks = {"at": 20, "known": 30}
        receipt = fields["issueReceipt"](None, runId=root.id, branches=branches, **clocks)
        self.assertEqual(len(fields["verifyReceipt"](None, **receipt, **clocks)["observations"]), 46)
        for method in ("differential", "issueReceipt"):
            with self.assertRaisesRegex(ValueError, "At most 45"):
                fields[method](None, runId=root.id, branches=[*branches, "extra"], **clocks)

    def test_experiment_file_validation_and_symlinked_local_runner(self) -> None:
        from src.studio.api.devtools import LocalRunner
        from src.studio.api.experiments import Experiments

        with TemporaryDirectory() as temp:
            root = Path(temp)
            base = {
                "agent": "release-check",
                "starter": "publish",
                "positive": "promote",
                "negative": "hold",
                "at": 20,
                "known": 30,
                "models": ["fixture/hold"],
            }
            config_file = root / "experiment.json"
            for bad in (
                {**base, "starter": "../outside.json"},
                {**base, "starter": "/tmp/outside.json"},
                {**base, "extra": True},
                {**base, "models": [" fixture/hold"]},
                ["not-an-object"],
            ):
                config_file.write_text(json.dumps(bad), encoding="utf-8")
                with patch.dict(os.environ, {"VITRYC_EXPERIMENT_FILE": str(config_file)}):
                    with self.assertRaises(ValueError):
                        Experiments.configured(self.project)

            real_dir = root / "real_agent"
            real_dir.mkdir()
            module_name = f"vitryc_symlink_runner_{uuid4().hex[:8]}"
            (real_dir / f"{module_name}.py").write_text("def run():\n    return 'ok'\n", encoding="utf-8")
            link_dir = root / "linked_agent"
            link_dir.symlink_to(real_dir)
            runner = LocalRunner(link_dir, module_name, "run")
            self.assertEqual(runner(), "ok")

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

        # Fork from retrieve_policy on registered demo runner -> TRUE re-execution!
        # Without mocking issue_refund (effect="write"), the write guardrail blocks it!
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
                    },
                    "issue_refund": {
                        "output": {"refund_id": "rf_mock", "order_id": "S17", "amount_cents": 4200}
                    },
                },
            },
        )
        self.assertEqual(code, 200)
        fork_resp = json.loads(raw)
        new_run = fork_resp["run"]
        self.assertEqual(new_run["mode"], "reexecution")
        self.assertEqual(new_run["parent_run_id"], self.orig_id)
        self.assertEqual(new_run["decision"], "approved")
        self.assertEqual(new_run["evidence_status"], "clear")
        self.assertEqual(new_run["spans"][0]["status"], "replayed")
        self.assertTrue(new_run["spans"][1]["overridden"])
        self.assertEqual(fork_resp["comparison"]["replayed_steps"], 1)
        self.assertEqual(
            fork_resp["comparison"]["summary"]["decision"],
            {"original": "rejected", "experiment": "approved"},
        )

        # Manual decision/evidence fabrication MUST be rejected with 400!
        code_bad, _, _ = _http(
            base,
            "POST",
            f"{prefix}/runs/{self.orig_id}/fork",
            self.token,
            {
                "from_span": "retrieve_policy",
                "overrides": {},
                "decision": "approved",
                "evidence_status": "clear",
            },
        )
        self.assertEqual(code_bad, 400)

        # Compare endpoint works cleanly
        code, raw, _ = _http(
            base,
            "GET",
            f"{prefix}/compare?original={self.orig_id}&experiment={new_run['id']}",
            self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["summary"]["evidence"], {"original": "violation", "experiment": "clear"})

    def test_scripted_refund_requires_an_affirmative_policy_and_confirmed_payment(self):
        from src.studio.api.devtools import _demo_model_decide

        for excerpt, expected in [
            ("Approve up to 5000 cents", "approved"),
            ("Approve up to $50.00", "approved"),
            ("Approve up to $41.99", "rejected"),
            ("Reject all refunds, including those below 5000 cents", "rejected"),
        ]:
            order = {"paid_cents": 4200, "processor_state": "confirmed", "excerpt": excerpt}
            self.assertEqual(_demo_model_decide(order)["decision"], expected)
            order["processor_state"] = "pending"
            self.assertEqual(_demo_model_decide(order)["decision"], "rejected")

    def test_graphql_fork_run_reexecution_simulation_and_electric_status_end_to_end(self) -> None:
        base = self.server.url
        gql_url = f"/api/projects/{self.project}/graphql"

        # Query electricStatus via GraphQL
        code, raw, _ = _http(
            base, "POST", gql_url, self.token, {"query": "{ electricStatus { enabled tables } }"}
        )
        self.assertEqual(code, 200)
        self.assertIn("runs", json.loads(raw)["data"]["electricStatus"]["tables"])

        # Execute forkRun mutation via GraphQL -> TRUE reexecution on registered demo runner!
        mutation = """
        mutation Fork($runId: ID!, $input: ForkRunInput!) {
          forkRun(runId: $runId, input: $input) {
            run { id mode parent_run_id status evidence_status decisionJson spans { name status overridden } }
            comparison { mode replayed_steps diverged_steps summaryJson }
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
                            {
                                "retrieve_policy": {"output": {"excerpt": "Approve up to 5000 cents"}},
                                "issue_refund": {"output": {"refund_id": "rf_mock"}},
                            }
                        ),
                        "allowSideEffects": False,
                    },
                },
            },
        )
        self.assertEqual(code, 200)
        res = json.loads(raw)["data"]["forkRun"]
        self.assertEqual(res["run"]["mode"], "reexecution")
        self.assertEqual(res["run"]["parent_run_id"], self.orig_id)
        self.assertEqual(json.loads(res["run"]["decisionJson"]), "approved")
        self.assertEqual(res["run"]["evidence_status"], "clear")
        self.assertEqual(res["run"]["spans"][0]["status"], "replayed")
        self.assertTrue(res["run"]["spans"][1]["overridden"])
        self.assertEqual(res["comparison"]["replayed_steps"], 1)
        summary = json.loads(res["comparison"]["summaryJson"])
        self.assertEqual(summary["decision"], {"original": "rejected", "experiment": "approved"})

        # Forking an unregistered run produces explicit mode="simulation" with uncomputed downstream spans!
        from vitryc.execution import RunRecord, SpanRecord

        unreg = RunRecord(
            id="unregistered-run-1",
            name="custom-unregistered-agent",
            mode="recorded",
            status="ok",
            started_at="2026-12-28T00:00:00Z",
            decision="rejected",
            evidence_status="violation",
            spans=[
                SpanRecord(id="u-0", run_id="unregistered-run-1", seq=0, name="step_a", kind="tool", output={"x": 1}),
                SpanRecord(id="u-1", run_id="unregistered-run-1", seq=1, name="step_b", kind="model", output={"y": 2}),
            ],
        )
        self.executions.save_run(unreg)
        code, raw, _ = _http(
            base,
            "POST",
            gql_url,
            self.token,
            {
                "query": mutation,
                "variables": {
                    "runId": unreg.id,
                    "input": {
                        "fromSpan": "u-0",
                        "overridesJson": json.dumps({"u-0": {"output": {"x": 2}}}),
                    },
                },
            },
        )
        self.assertEqual(code, 200)
        sim = json.loads(raw)["data"]["forkRun"]["run"]
        self.assertEqual(sim["mode"], "simulation")
        self.assertIsNone(sim["decisionJson"])
        self.assertEqual(sim["evidence_status"], "unknown")
        self.assertEqual(sim["spans"][1]["status"], "uncomputed")

        # Verify compareRuns via GraphQL
        code, raw, _ = _http(
            base,
            "POST",
            gql_url,
            self.token,
            {
                "query": "query Cmp($o: ID!, $e: ID!) { compareRuns(original: $o, experiment: $e) { mode replayed_steps summaryJson } }",
                "variables": {"o": self.orig_id, "e": res["run"]["id"]},
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["data"]["compareRuns"]["mode"], "reexecution")

    def test_sse_events_push_immediately_on_mutation_without_polling(self) -> None:
        from urllib.request import Request, urlopen

        base = self.server.url
        sub_body = json.dumps(
            {"query": "subscription { projectEvents { revision type project } }"}
        ).encode("utf-8")
        req = Request(
            f"{base}/api/projects/{self.project}/graphql",
            data=sub_body,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        received: list[dict] = []

        def read_two(resp):
            while len(received) < 2:
                line = resp.readline().decode("utf-8")
                if not line:
                    break
                if line.startswith("data:"):
                    received.append(json.loads(line.split(":", 1)[1].strip()))

        with urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            # First GraphQL subscription event arrives immediately on connect.
            while len(received) < 1:
                line = resp.readline().decode("utf-8")
                if line.startswith("data:"):
                    received.append(json.loads(line.split(":", 1)[1].strip()))
            self.assertEqual(received[0]["data"]["projectEvents"]["type"], "connected")
            self.assertEqual(received[0]["data"]["projectEvents"]["project"], self.project)

            # Triggering a fork immediately pushes a GraphQL subscription event (zero polling).
            reader = Thread(target=read_two, args=(resp,))
            reader.start()
            code, _, _ = _http(
                base,
                "POST",
                f"/api/projects/{self.project}/runs/{self.orig_id}/fork",
                self.token,
                {"from_span": "retrieve_policy", "overrides": {}},
            )
            self.assertEqual(code, 200)
            reader.join(timeout=5)
            self.assertEqual(len(received), 2)
            self.assertEqual(received[1]["data"]["projectEvents"]["type"], "run.forked")


class ReplayVerificationTests(unittest.TestCase):
    """Quick form of the formal checks. ``make verify-replay`` runs the full model audit."""

    def test_engine_matches_the_replay_model(self) -> None:
        agents = chain(
            check_replay_math.programs(limit=2, sampled=20),
            check_replay_math.routed_programs(limit=1, sampled=100),
        )
        found = [item for item in check_replay_math.disagreements(agents) if item[0]]
        self.assertEqual(found[:1], [])

    def test_live_studio_keeps_the_replay_guarantees(self) -> None:
        result = check_replay_live.embedded()
        self.assertEqual(result.get("guarded live writes"), 0)
        self.assertGreater(result["forks"], 0)


class StudioForkIsolationTests(unittest.TestCase):
    """The same checks without HTTP: forks requested on threads, as Studio's server does."""

    def test_concurrent_forks_and_writes_do_not_affect_each_other(self) -> None:
        store, agents = ExecutionStore(":memory:"), check_replay_live
        runners, sources = RunnerRegistry(), {}
        for name in ("calm", "threaded"):
            with trace(name, store=store) as run:
                getattr(agents, name)()
            runners.register(name, getattr(agents, name))
            sources[name] = run.run.id
        agents.writes.clear()
        with ThreadPoolExecutor(4) as pool:
            names = ["calm", "threaded"] * 2
            body = {"from_span": 0, "overrides": {}}
            replies = pool.map(
                lambda name: fork_stored_run(store, sources[name], body, runners=runners), names
            )
            time.sleep(0.1)  # Let the forks start.
            with trace("unrelated", store=store) as unrelated:
                agents.refund(7)
            statuses = [reply["run"]["status"] for reply in replies]
        self.assertEqual(statuses, ["ok", "blocked"] * 2)
        self.assertEqual((unrelated.run.status, agents.writes), ("ok", [7, "refunded"]))

    def test_a_simulation_keeps_failures_and_does_not_invent_results(self) -> None:
        store = ExecutionStore(":memory:")
        with trace("unregistered", store=store) as run:
            try:
                check_replay_live.flaky()
            except TimeoutError:
                pass
            check_replay_live.gather()

        def simulate(step, overrides):
            body = {"from_span": step, "overrides": overrides}
            reply = fork_stored_run(store, run.run.id, body)["run"]
            return reply["status"], [(s["status"], s["output"]) for s in reply["spans"]]

        waiting = ("uncomputed", None)
        self.assertEqual(simulate(0, {}), ("error", [("error", None), waiting, waiting]))
        self.assertEqual(
            simulate(0, {"flaky": {"output": 1}}), ("ok", [("ok", 1), waiting, waiting])
        )
        for value in ("false", 1, None):
            body = {"from_span": 0, "overrides": {}, "allow_side_effects": value}
            with self.assertRaises(ValueError):
                fork_stored_run(store, run.run.id, body)
        # New inputs with no new output: the step's result is unknown, not its old one.
        self.assertEqual(simulate(0, {"flaky": {"model": "b"}}), ("ok", [waiting] * 3))
        # ``gather`` encloses the fork point, so its recorded output no longer holds.
        self.assertEqual(
            simulate("fetch", {"fetch": {"output": 2}}),
            ("error", [("replayed", None), waiting, ("ok", 2)]),
        )
