"""Offline, read-only CI entry point for a fresh Vitryc Core checkout. Never publishes."""

import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def main():
    run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "src/engine", "-t", "."],
        cwd=ROOT,
        check=True,
    )
    run([sys.executable, "-B", "-m", "examples.quickstart"], cwd=ROOT, check=True)
    with TemporaryDirectory() as temp:

        def cli(*args):
            return run(
                [sys.executable, "-B", ROOT / "run.py", *args],
                cwd=temp,
                capture_output=True,
                text=True,
                check=True,
            )

        cli("init", "review", "--use-case", "refund-dispute")
        for cutoff, status in [
            ("10", "unknown"),
            ("12", "clear"),
            ("15", "violation"),
            ("12", "clear"),
        ]:
            result = cli(
                "--project",
                "review",
                "claim",
                "review/trace.json",
                "--contract",
                "refund-dispute-v1",
                "--at",
                "10",
                "--known",
                cutoff,
            )
            if json.loads(result.stdout)["status"] != status:
                raise ValueError("Dispute replay disagrees with the synthetic reference")
    print("Core checks passed; no publication or deployment authorization")


if __name__ == "__main__":
    main()
