"""Collect a private, minimized comparison set. Host only, one GitHub read per listed run."""

import argparse
from pathlib import Path
import json
import subprocess

from vitryc.adapters import _int
from .ci_history import REPOSITORY, WORKFLOW


def _fetch(path, query):
    return subprocess.check_output(
        [
            "gh",
            "api",
            "--hostname",
            "github.com",
            f"repos/{REPOSITORY}/actions/{path}",
            "--jq",
            query,
        ],
        timeout=30,
    )


def collect(folder: Path):
    folder.mkdir(mode=0o700)
    (folder / "revisions.txt").write_bytes(subprocess.check_output(["git", "rev-list", "--all"]))
    data = _fetch(
        f"workflows/{WORKFLOW}/runs?per_page=100",
        "{total_count, workflow_runs:[.workflow_runs[]|{repository:{full_name:.repository.full_name}, id, workflow_id, run_attempt, head_sha, created_at, status, conclusion, event}]}",
    )
    listing = json.loads(data)
    rows = listing["workflow_runs"]
    if not 0 < len(rows) <= 100 or len(rows) != listing["total_count"]:
        raise ValueError("Require a complete single-page workflow history (1–100 runs)")
    (folder / "observations.json").write_bytes(data)
    for row in rows:
        run, attempt = _int(row["id"]), _int(row["run_attempt"])
        jobs = _fetch(
            f"runs/{run}/attempts/{attempt}/jobs?per_page=100",
            "{total_count,jobs:[.jobs[]|{id,run_id,run_attempt,head_sha,name,status,conclusion}]}",
        )
        (folder / f"{run}-{attempt}.json").write_bytes(jobs)
    print(f"Collected {len(rows)} attempt job listings. Review privately; do not commit.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="New private directory, outside the checkout")
    collect(parser.parse_args().folder)
