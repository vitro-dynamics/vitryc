"""Reviewer-controlled crossover on the two exact, inspected GX-55 revisions.

Run in the development Git checkout. This is not a runner for arbitrary agent code.
No shell, checkout mutation, working tree imports, package installs or external services.
"""

from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory

from observe_git import observe, git

ROOT = Path(__file__).resolve().parents[1]
BASE = "a8b2d56dad9ecd1e7222b2fd0db96ff4202d209d"
HEAD = "40f73326977dbad5a2ce6d718bfc33ae5240e7a8"
SUITE = "f0ff91bc80c48f26058441607f7fa0cda7940612"
# Preserve the exact historical path and suite without adapting old evidence.
(PATH,) = git("diff", "--name-only", BASE, HEAD).stdout.decode().splitlines()
PACKAGE, filename = PATH.split("/")
if filename != "history.py" or not PACKAGE.isidentifier():
    raise SystemExit("Unexpected historical layout")


def run():
    observed = observe(BASE, HEAD)
    if not observed["ancestor"] or observed["paths"] != [PATH]:
        raise SystemExit("Unexpected change set")
    suite_source = git("cat-file", "blob", SUITE).stdout
    if (
        git("rev-parse", "argus-0.15-source:tests/test_agent_acceptance.py").stdout.decode().strip()
        != SUITE
    ):
        raise SystemExit("Reviewer checks changed")
    rows = []
    for revision, source in [(BASE, BASE), (BASE, HEAD), (HEAD, BASE), (HEAD, HEAD)]:
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / PACKAGE).mkdir()
            for path in (
                git("ls-tree", "--name-only", "-r", revision, "--", PACKAGE)
                .stdout.decode()
                .splitlines()
            ):
                if path.endswith((".py", ".json")):
                    (directory / path).write_bytes(
                        git("show", f"{source if path == PATH else revision}:{path}").stdout
                    )
            (directory / "test_agent_acceptance.py").write_bytes(suite_source)
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    'import sys,unittest; sys.path.insert(0, "."); unittest.main(module="test_agent_acceptance",verbosity=2)',
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0 and "Ran 5 tests" in result.stderr:
                outcome = "5 passed"
            elif result.returncode and "cannot import name 'compare'" in result.stderr:
                outcome = "feature missing at import"
            else:
                raise SystemExit(result.stderr)
            rows.append({"tree": revision, "history_module": source, "result": outcome})
    return {
        "suite": SUITE,
        "rows": rows,
        "limit": "Fixed local code substitution, not attribution of human or model intent.",
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
