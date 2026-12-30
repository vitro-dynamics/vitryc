"""Offline retrospective: compare GitHub's latest run observations with SQL and Studio.

Inputs are minimized, operator-supplied workflow metadata and a separate Git
revision inventory. No provider access or code from the observed revisions.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import time

from src.studio.api.record_review import ReviewDirectory
from src.studio.ci_review import record, record_pair
from vitryc import GitHubRun
from vitryc.adapters import _int, document
from vitryc.execution import ExecutionStore

REPOSITORY = "vitro-dynamics/vitryc"
WORKFLOW = 471240882


def _baseline(rows):
    """Independently classify the same rows. Input scope is validated before this query."""
    with closing(sqlite3.connect(":memory:")) as sql:
        sql.execute(
            "CREATE TABLE runs(head TEXT, id INTEGER PRIMARY KEY, event TEXT, status TEXT, result TEXT)"
        )
        sql.executemany(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?)",
            [(r["head_sha"], r["id"], r["event"], r["status"], r["conclusion"]) for r in rows],
        )
        sql.execute("""CREATE VIEW outcomes AS SELECT *, CASE
            WHEN status='completed' AND result='success' THEN 'supported'
            WHEN status='completed' AND result='failure' THEN 'contradicted'
            ELSE 'missing_field' END AS finding FROM runs""")
        single = dict(sql.execute("SELECT id, finding FROM outcomes"))
        pairs = {}
        for head, coverage, failures in sql.execute("""SELECT head, CASE
            WHEN sum(event NOT IN ('push','pull_request')) > 0 OR count(DISTINCT event) < count(*)
                THEN 'ambiguous_runs'
            WHEN count(*) < 2 THEN 'missing_run'
            WHEN sum(finding='missing_field') > 0 THEN 'unresolved_run'
            ELSE 'complete' END, sum(finding='contradicted') FROM outcomes GROUP BY head"""):
            if coverage == "complete":
                reason = "contradicted" if failures else "supported"
            else:
                reason = "missing_field" if coverage == "unresolved_run" else "unavailable"
            pairs[head] = (reason, coverage)
    return single, pairs


def compare_jobs(rows, folder):
    """Separate GitHub endpoint, same provider. Require both named jobs for this workflow."""
    outcomes = Counter()
    counts = Counter()
    job_ids = set()
    for row in rows:
        file = folder / f"{_int(row['id'])}-{_int(row['run_attempt'])}.json"
        data = document(file.read_bytes())
        jobs = data["jobs"]
        if (
            not isinstance(jobs, list)
            or len(jobs) != _int(data["total_count"])
            or len(jobs) != 2
            or {job["name"] for job in jobs} != {"product", "images"}
        ):
            raise ValueError("Missing, duplicate or unexpected job for the two-job comparison")
        for job in jobs:
            job_id = _int(job["id"])
            if (
                job_id in job_ids
                or _int(job["run_id"]) != row["id"]
                or _int(job["run_attempt"]) != row["run_attempt"]
                or job["head_sha"] != row["head_sha"]
            ):
                raise ValueError("Job identity does not match the nominated attempt")
            job_ids.add(job_id)
        if any(
            job["status"] != "completed" or job["conclusion"] not in ("success", "failure")
            for job in jobs
        ):
            if row["status"] == "completed" and row["conclusion"] in ("success", "failure"):
                raise ValueError("Unresolved job cannot corroborate a decisive workflow conclusion")
            counts["unresolved"] += 1
            continue
        failed = sorted(job["name"] for job in jobs if job["conclusion"] == "failure")
        expected = "failure" if failed else "success"
        if row["status"] != "completed" or expected != row["conclusion"]:
            raise ValueError("Job outcomes disagree with workflow conclusion")
        counts["matched"] += 1
        outcomes["+".join(failed) or "none"] += 1
    return dict(
        jobs=len(job_ids),
        matched=counts["matched"],
        unresolved=counts["unresolved"],
        failed_jobs_by_run=outcomes,
    )


def replay(listing, revisions, *, known):
    rows = listing["workflow_runs"]
    if not isinstance(rows, list) or not rows or len(rows) != _int(listing["total_count"]):
        raise ValueError("Require a complete, nonempty workflow listing")
    groups = defaultdict(list)
    ids = set()
    for row in rows:
        head = row["head_sha"]
        if (
            not re.fullmatch(r"[a-f0-9]{40}", head)
            or head not in revisions
            or row["workflow_id"] != WORKFLOW
            or row["repository"]["full_name"] != REPOSITORY
            or row["id"] in ids
            or not isinstance(row["event"], str)
        ):
            raise ValueError("Unknown revision, wrong workflow or duplicate run")
        ids.add(row["id"])
        groups[head].append(row)
    single, pairs = _baseline(rows)
    counts = {kind: Counter() for kind in ("attempts", "pairs", "wrong_revision")}
    checks = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for row in rows:
            selector = GitHubRun(
                REPOSITORY, row["head_sha"], WORKFLOW, row["id"], row["run_attempt"], known
            )
            checks.append(("attempts", record(root, selector, row), single[row["id"]], None))
        for head, group in sorted(groups.items()):
            batch = dict(total_count=len(group), workflow_runs=group)
            reason, coverage = pairs[head]
            pair = record_pair(root, REPOSITORY, head, WORKFLOW, known, batch)
            checks.append(("pairs", pair, reason, coverage))
            if coverage == "complete":
                # Deliberate negative control, not another naturally occurring observation.
                wrong = ("0" if head[0] != "0" else "1") + head[1:]
                checks.append(
                    (
                        "wrong_revision",
                        record_pair(root, REPOSITORY, wrong, WORKFLOW, known, batch),
                        "unavailable",
                        "identity_mismatch",
                    )
                )
        reviews = ReviewDirectory(root / "reviews")
        with closing(ExecutionStore(root / "runs.sqlite3")) as db:
            for kind, actual, expected, coverage in checks:
                result = reviews.lookup(db.get_run(actual["recording"]))
                if (
                    not result
                    or result["state"] != "recomputed"
                    or result["reason"] != actual["reason"]
                ):
                    raise ValueError("Receipt did not reproduce")
                binding = "unavailable" if expected == "unavailable" else "eligible"
                reference = {"supported": "passed", "contradicted": "failed"}.get(
                    expected, "unknown"
                )
                if (
                    result["reason"] != expected
                    or json.loads(result["canonical"])["binding"] != binding
                    or actual["binding"] != binding
                    or result["coverage"] != coverage
                    or actual["observation"].get("coverage") != coverage
                    or result["reference"] != reference
                    or result["verdict"] != ("passed" if expected == "supported" else "unknown")
                ):
                    raise ValueError(f"{kind} disagreed with comparator on {actual['head']}")
                finding = expected if expected in ("supported", "contradicted") else "withheld"
                counts[kind][finding] += 1
    return dict(
        repository=REPOSITORY,
        workflow=WORKFLOW,
        observed_at=known,
        runs=len(rows),
        heads=len(groups),
        receipts_recomputed=len(checks),
        **counts,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Private snapshot from lab.verification.ci_collect"
    )
    folder = parser.parse_args().folder
    raw = (folder / "observations.json").read_bytes()
    listing = document(raw)
    report = replay(
        listing, set((folder / "revisions.txt").read_text().splitlines()), known=int(time.time())
    )
    report["job_check"] = compare_jobs(listing["workflow_runs"], folder)
    report["input_sha256"] = sha256(raw).hexdigest()
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
