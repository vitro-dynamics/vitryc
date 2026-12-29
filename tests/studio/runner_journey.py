"""Exercise the console command from an unrelated directory, after the web build."""

import os
from pathlib import Path
import py_compile
import re
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from lab.verification.check_replay_live import Studio

ROOT = Path(__file__).resolve().parents[2]


def check(folder: Path) -> None:
    snippets = re.findall(r"```python\n(.*?)```", (ROOT / "README.md").read_text(), re.S)
    for name in ("my_agent.py", "debug.py"):
        code, = [s for s in snippets if s.startswith("# " + name)]
        (folder / name).write_text(code)
    module = folder / "my_agent.py"
    timestamp = (1700000000, 1700000000)
    os.utime(module, timestamp)
    py_compile.compile(str(module), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    subprocess.run([sys.executable, "debug.py"], cwd=folder, check=True, timeout=20)
    command = [
        str(Path(sys.executable).with_name("vitryc")), "studio", "--port", "0",
        "--db", ".vitryc/traces.sqlite3", "--runner", "refund-agent=my_agent:run_agent",
    ]
    refused = subprocess.run(
        command, cwd=folder, env={**os.environ, "VITRYC_STUDIO_BIND": "0.0.0.0"},
        capture_output=True, timeout=10,
    )
    assert refused.returncode == 2 and b"loopback" in refused.stderr
    with subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, text=True) as process:
        try:
            first = process.stdout.readline().strip()
            assert first.startswith("Vitryc Studio "), "Studio did not start"
            process.stdout.readline()
            process.stdout.readline()
            api = Studio(first.split()[-1], process.stdout.readline().strip())
            runs = api.get("/runs")["runs"]
            root, = [row["id"] for row in runs if row["mode"] == "recorded"]
            request = {"from_span": "retrieve_policy", "overrides": {}}
            code, body = api.fork(root, **request, allow_side_effects=True)
            assert code == 400, code
            control = api.fork_graphql(root, "retrieve_policy", {})
            assert control["mode"] == "reexecution", control
            request["overrides"] = {"retrieve_policy": {"output": {"ceiling_cents": 5000}}}
            code, body = api.fork(root, **request)
            assert code == 200, code
            run = body["run"]
            assert run["mode"] == "reexecution" and run["decision"] == "approved"
            assert run["spans"][0]["status"] == "replayed"
            # Save a same-size fix in the same timestamp tick. No override can mask stale code.
            module.write_text(module.read_text().replace("2000", "5000"))
            os.utime(module, timestamp)
            code, body = api.fork(root, from_span="db_lookup", overrides={})
            assert code == 200 and body["run"]["decision"] == "approved"
            assert body["run"]["overrides"] == {}
            assert all(s["status"] == "ok" for s in body["run"]["spans"])
            assert api.get("/runs/" + root)["decision"] == "rejected"
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                process.kill()
                raise


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check(Path(temp))
    print("README runner: isolated profile, guarded control and intervention verified.")
