"""Audit Fork & Replay through a live Studio over HTTP: REST, GraphQL and SQLite together.

    python -B -m lab.verification.check_replay_live
        Starts Studio on a free loopback port with a temporary database and agents whose
        write tools count every real call.

    VITRYC_TOKEN=<owner token> python -B -m lab.verification.check_replay_live --url http://127.0.0.1:8129
        Audits a Studio that is already running. It forks the bundled synthetic refund run
        at every step, so it adds fork records to that database. Write tools stay blocked.
        --run <id> audits another recorded run; its registered agent's read steps, including
        any paid model calls, will execute.
"""

import argparse
from collections import Counter
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from vitryc.execution import RUNNERS, ExecutionStore, tool, trace

DEMO = "refund-investigation-agent"
FORK = """mutation Fork($runId: ID!, $input: ForkRunInput!) {
  forkRun(runId: $runId, input: $input) { run { id status mode } }
}"""


class Studio:
    def __init__(self, url, token):
        self.address, self.token = urlsplit(url), token
        projects = self.call("GET", "/api/me")[1]["projects"]
        owned = [p["id"] for p in projects if p["role"] in ("owner", "reviewer")]
        if not owned:
            raise SystemExit("This token cannot fork runs in any project")
        self.prefix = f"/api/projects/{owned[0]}"

    def call(self, method, path, body=None):
        connection = HTTPConnection(self.address.hostname, self.address.port or 80, timeout=30)
        headers = {"Authorization": f"Bearer {self.token}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            data = None if body is None else json.dumps(body)
            connection.request(method, path, data, headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def get(self, path):
        code, body = self.call("GET", self.prefix + path)
        assert code == 200, (path, code, body)
        return body

    def fork(self, run_id, **body):
        return self.call("POST", f"{self.prefix}/runs/{run_id}/fork", body)

    def fork_graphql(self, run_id, step, overrides):
        fields = {"fromSpan": step, "overridesJson": json.dumps(overrides)}
        code, body = self.call(
            "POST",
            self.prefix + "/graphql",
            {"query": FORK, "variables": {"runId": run_id, "input": fields}},
        )
        assert code == 200 and "errors" not in body, (code, body)
        return body["data"]["forkRun"]["run"]


def enclosing(spans, span):
    """IDs of the steps that contain ``span``."""
    by_id, found = {s["id"]: s for s in spans}, set()
    while span["parent_id"] in by_id:
        span = by_id[span["parent_id"]]
        found.add(span["id"])
    return found


def check_fork(original, forked, target):
    """Properties of any guarded fork, judged only from what Studio serves."""
    ids = {s["id"] for s in forked["spans"]}
    assert forked["parent_run_id"] == original["id"], "fork lost its source run"
    assert forked["forked_from_span_id"] == target["id"], "fork points at another step"
    assert len({s["seq"] for s in forked["spans"]}) == len(ids), "duplicate step numbers"
    for span in forked["spans"]:
        assert span["parent_id"] is None or span["parent_id"] in ids, f"dangling parent: {span}"
        if span["effect"] != "read" and span["status"] in ("ok", "error"):
            simulated = forked["mode"] == "simulation"
            assert span["overridden"] or simulated, f"write step ran: {span}"
    after = {s["seq"]: s for s in forked["spans"]}
    around = enclosing(original["spans"], target)
    for span in original["spans"]:
        if span["seq"] < target["seq"] and span["id"] not in around:
            copy = after.get(span["seq"])
            assert copy is not None, f"upstream step missing: {span['name']}"
            assert copy["replayed_from_span_id"] == span["id"], f"not replayed: {copy}"
            assert (copy["output"], copy["error"]) == (span["output"], span["error"]), copy


def audit(studio, run_id):
    counts = Counter()
    original = studio.get(f"/runs/{run_id}")
    recorded = {
        s["id"]: {"output": s["output"]} for s in original["spans"] if s["error"] is None
    }
    for target in original["spans"]:
        edit = {target["id"]: {"output": {"audit": "edited"}}}
        for overrides in ({}, edit):
            code, reply = studio.fork(run_id, from_span=target["id"], overrides=overrides)
            assert code == 200, (code, reply)
            stored = studio.get(f"/runs/{reply['run']['id']}")
            assert stored == reply["run"], "the reply and the stored run differ"
            check_fork(original, stored, target)
            query = f"/compare?original={run_id}&experiment={stored['id']}"
            assert studio.get(query) == reply["comparison"], "comparisons differ"
            if overrides:
                around = enclosing(original["spans"], target)
                after = {s["seq"]: s for s in stored["spans"]}
                if any(
                    s["id"] in around and after[s["seq"]]["status"] == "blocked"
                    for s in original["spans"]
                ):
                    assert stored["status"] == "blocked"  # Guarded before reaching the edit.
                else:
                    edited = after[target["seq"]]
                    assert edited["overridden"], "the override was dropped"
                    assert edited["output"] == {"audit": "edited"}, edited

            summary = studio.fork_graphql(run_id, target["id"], overrides)
            twin = studio.get(f"/runs/{summary['id']}")
            check_fork(original, twin, target)
            shape = [[(s["seq"], s["name"], s["status"]) for s in r["spans"]] for r in (stored, twin)]
            assert shape[0] == shape[1], f"REST and GraphQL forks differ: {shape}"
            counts["forks"] += 2

    # Feeding every step its own recorded output must reproduce the recorded outcome.
    first = original["spans"][0]
    if original["status"] == "ok" and stored["mode"] == "reexecution":
        code, reply = studio.fork(run_id, from_span=first["id"], overrides=recorded)
        assert code == 200, (code, reply)
        for key in ("status", "decision", "evidence_status", "evidence"):
            assert reply["run"][key] == original[key], f"unchanged replay altered {key}"
        counts["unchanged replays"] += 1

    good = {"from_span": first["id"], "overrides": {}}
    before = len(studio.get("/runs")["runs"])
    for bad in (
        {"allow_side_effects": "false"},
        {"allow_side_effects": 1},
        {"allow_side_effects": None},
        {"name": 123},
        {"name": "   "},
        {"decision": "approved"},
        {"evidence_status": "clear"},
        {"overrides": []},
        {"from_span": 10**6},
    ):
        code, reply = studio.fork(run_id, **{**good, **bad})
        assert code == 400, f"accepted {bad}: {code} {reply}"
        counts["rejected inputs"] += 1
    assert len(studio.get("/runs")["runs"]) == before, "a rejected request created a run"
    return counts


def embedded():
    """Run Studio here with counting agents, where a leaked write is directly observable."""
    from src.studio.api.devtools import seed_devtools_runs
    from src.studio.api.local_store import LocalStore
    from src.studio.api.server import Server

    writes = []

    @tool()
    def fetch():
        return {"cents": 4200}

    @tool()
    def gather():
        return {"order": fetch()}

    @tool()
    def flaky():
        raise TimeoutError("processor timed out")

    @tool(effect="external")
    def notify(text):
        writes.append(text)
        return "sent"

    @tool(effect="write")
    def refund(cents):
        writes.append(cents)
        return notify("refunded")

    def nested():
        order = gather()
        try:
            flaky()
        except TimeoutError:
            pass
        return refund(order["order"]["cents"])

    def failing():
        gather()
        return flaky()

    with TemporaryDirectory() as tmp:
        store = LocalStore(Path(tmp) / "studio.sqlite3")
        store.install()
        _, token = store.create_owned("Audit", "Replay")
        executions = ExecutionStore(Path(tmp) / "traces.sqlite3")
        runs = {DEMO: seed_devtools_runs(executions)[0]}
        for name, fn in {"nested": nested, "failing": failing, "unregistered": nested}.items():
            try:
                with trace(name, store=executions) as session:
                    session.set_decision(fn())
            except TimeoutError:
                pass
            runs[name] = session.run.id
        prior_runners = {k: RUNNERS.get(k) for k in ("nested", "failing")}
        RUNNERS.register("nested", nested)
        RUNNERS.register("failing", failing)
        writes.clear()

        server = Server(store, {}, port=0, executions=executions)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            studio, counts = Studio(server.url, token), Counter()
            for name, run_id in runs.items():
                counts += audit(studio, run_id)
                assert not writes, f"{name}: live side effects during guarded forks: {writes}"
            counts["guarded live writes"] = len(writes)

            # Positive control: an explicit opt-in does reach the counters.
            code, _ = studio.fork(
                runs["nested"], from_span="refund", overrides={}, allow_side_effects=True
            )
            assert code == 200 and writes == [4200, "refunded"], (code, writes)
            counts["opted-in writes"] = len(writes)

            # A labelled fork keeps its label on disk and can itself be forked again.
            writes.clear()
            code, reply = studio.fork(runs["nested"], from_span=0, overrides={}, name="attempt 1")
            assert code == 200 and studio.get(f"/runs/{reply['run']['id']}")["name"] == "attempt 1"
            code, again = studio.fork(reply["run"]["id"], from_span=0, overrides={})
            assert code == 200 and again["run"]["mode"] == "reexecution" and not writes, again
            return dict(counts)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            for key, old in prior_runners.items():
                if old is None:
                    RUNNERS._runners.pop(key, None)
                else:
                    RUNNERS.register(key, old)


def attached(url, run_id):
    token = os.environ.get("VITRYC_TOKEN")
    if not token:
        raise SystemExit("Set VITRYC_TOKEN to the owner token Studio printed at startup")
    studio = Studio(url, token)
    if run_id is None:
        runs = studio.get("/runs")["runs"]
        run_id = next((r["id"] for r in runs if (r["name"], r["mode"]) == (DEMO, "recorded")), None)
        if run_id is None:
            raise SystemExit("The bundled demo run is not in this Studio; pass --run <id>")
    return dict(audit(studio, run_id))


def main():
    parser = argparse.ArgumentParser(description="Audit Fork & Replay through a live Studio")
    parser.add_argument("--url", help="Address of a running Studio (default: start one)")
    parser.add_argument("--run", help="Recorded run ID to audit, with --url")
    args = parser.parse_args()
    if args.run and not args.url:
        parser.error("--run needs --url")
    try:
        result = attached(args.url, args.run) if args.url else embedded()
    except AssertionError as failure:
        sys.exit(f"Live replay audit failed: {failure}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O: the audit uses assertions")
    main()
