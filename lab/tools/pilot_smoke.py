"""Exercise the installed CLI and HTTP service with disposable evidence, from outside the source tree."""

import base64
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from vitryc import Vitryc


def cli(*args, expected=0):
    result = subprocess.run([sys.executable, "-m", "lab", *args], capture_output=True, text=True, timeout=20)
    if result.returncode != expected:
        raise RuntimeError(f"Unexpected exit {result.returncode}: {result.stderr}")
    return json.loads(result.stdout)


def exercise(project):
    # Choose an ephemeral port; no browser, host port or existing project needed.
    users = project.parent / "credentials"
    cli("access-init", users, "op:operator", "jo:reviewer", "kim:viewer")
    process = subprocess.Popen(
        [
            sys.executable, "-m", "lab",
            "--project",
            str(project),
            "serve",
            "--port",
            "0",
            "--allow-ingest",
            "--allow-otlp",
            "--accounts",
            str(users / "accounts.json"),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        banner = process.stdout.readline()
        if not banner.startswith("Open http://127.0.0.1:"):
            raise RuntimeError("Local service did not start")
        base = banner.split()[1].rstrip("/")

        def request(path, payload=None, expected=200, user="op", compressed=False):
            data = None if payload is None else json.dumps(payload).encode()
            headers = {"Content-Type": "application/json"}
            if user:
                password = (users / (user + ".password")).read_text().strip()
                headers["Authorization"] = (
                    "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
                )
            if compressed:
                data = gzip.compress(data)
                headers["Content-Encoding"] = "gzip"
            req = Request(base + path, data, headers)
            try:
                response = urlopen(req, timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                body = response.read().decode()
                assert response.status == expected, body
                return body

        assert json.loads(request("/readyz"))["ready"]
        request("/operations", expected=401, user=None)
        assert "Investigations" in request("/operations")
        assert "Trust playback" in request("/trust", user="kim")
        trust = json.loads(request("/trust-decisions", user="kim"))
        assert trust["source"] == "demo"
        view = json.loads(
            request("/trust-replay", {"decision_id": trust["items"][0]["decision_id"]}, user="kim")
        )
        assert not view["reproduced"] and view["decision"] == "permit"
        assert [f["status"] for f in view["frames"]] == ["unknown", "unknown", "clear", "violation"]
        assert (
            json.loads(
                request(
                    "/snapshot",
                    {"doc": view["graph"], "target": "completion", "at": 0, "known": 3},
                    user="kim",
                )
            )["status"]
            == "clear"
        )
        assert "Contract builder" in request("/builder")
        starter = json.loads(request("/starter"))
        spec = starter["contracts"]["publish-v1"]
        draft = {
            **spec,
            "id": "local-v2",
            "trace": starter["trace"],
            "at": 20,
            "known": 25,
            "requirements": [dict(id=k, **row) for k, row in spec["requirements"].items()],
        }
        assert json.loads(request("/draft", draft))["finding"]["status"] == "clear"
        assert "local-v2" not in request("/contracts")
        assert not (project / "history.sqlite3").exists()
        query = 'mutation Save($d:TraceInput!, $v:Int!){ingest(contract:"publish-v1",trace:$d,expectedVersion:$v){version created}}'
        trace = json.loads((project / "trace.json").read_text())

        def save(events, version):
            return json.loads(
                request(
                    "/graphql",
                    {"query": query, "variables": {"d": {**trace, "events": events}, "v": version}},
                )
            )

        assert save(trace["events"][:2], 0)["data"]["ingest"]["version"] == 1
        assert save(trace["events"], 0)["errors"][0]["extensions"]["code"] == "VERSION_CONFLICT"
        assert save(trace["events"], 1)["data"]["ingest"]["version"] == 2
        assert not save(trace["events"], 2)["data"]["ingest"]["created"]
        rows = json.loads(request("/investigations", {"offset": 0}))["items"]
        assert len(rows) == 1 and rows[0]["status"] == "violation" and rows[0]["version"] == 2
        ref = {"run": "release-42", "version": 2}
        note = {
            **ref,
            "reviewer": "op",
            "note": "Recheck corrected build",
            "disposition": "escalate",
        }
        request("/reviews", note, expected=403, user="kim")
        assert json.loads(request("/reviews", note, user="jo"))["reviewer"] == "jo"
        exported = json.loads(request("/review-export", ref, user="kim"))
        assert (
            exported["change"]["before"] == "clear" and exported["finding"]["status"] == "violation"
        )
        client = Vitryc(project)
        for tick, status, code in [(21, "unknown", 3), (25, "clear", 0), (30, "violation", 1)]:
            snapshot = 'query At($k:Tick!){snapshot(run:"release-42",version:2,target:"publish",at:20,known:$k){status}}'
            view = json.loads(request("/graphql", {"query": snapshot, "variables": {"k": tick}}))
            assert view["data"]["snapshot"]["status"] == status
            assert client.replay("release-42", version=2, at=20, known=tick)["status"] == status
            assert (
                cli(
                    "--project",
                    project,
                    "claim",
                    project / "trace.json",
                    "--contract",
                    "publish-v1",
                    "--at",
                    "20",
                    "--known",
                    str(tick),
                    "--gate",
                    expected=code,
                )["status"]
                == status
            )
        span = {
            "traceId": "a" * 32,
            "spanId": "b" * 16,
            "startTimeUnixNano": "1000000",
            "endTimeUnixNano": "2000000",
            "status": {"code": 1},
        }
        batch = {"resourceSpans": [{"scopeSpans": [{"spans": [span]}]}]}
        batch["resourceSpans"][0]["scopeSpans"][0]["spans"].append({**span, "traceId": "d" * 32})
        for compressed in (True, False):
            assert json.loads(request("/v1/traces", batch, compressed=compressed)) == {}
        assert len(client.runs()) == 4
    finally:
        process.terminate()
        process.wait(timeout=5)
        process.stdout.close()


def main():
    if not __debug__:
        raise SystemExit("Run smoke checks without Python optimization")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "pilot"
        cli("init", project)
        exercise(project)
        assert cli("--project", project, "doctor")["ready"]
        cli("--project", project, "backup", root / "snapshot")
        restore = cli("restore", root / "snapshot", root / "copy")
        assert restore["versions"] == 4 and restore["reviews"] == 1
        retained = cli("--project", project, "retain", root / "recent", "--max-runs", "3")
        assert retained["reviews"] == 1
        restored = Vitryc(root / "copy")
        assert restored.runs() == Vitryc(project).runs()
        assert restored.replay("release-42", version=1, at=20, known=30)["status"] == "clear"
        assert restored.replay("release-42", version=2, at=20, known=30)["status"] == "violation"
        print(
            "PASS: roles, reviews, draft, SDK/CLI/GraphQL parity, stale writes, gzip OTLP, recovery and retention"
        )


if __name__ == "__main__":
    main()
