"""Timed synthetic local-disk scale run; Linux RSS, single process, no model calls."""

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
import platform
import resource
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter as clock

from vitryc import Vitryc, operations, workspace, sdk


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def summary(latencies, batch=1):
    ordered = sorted(latencies)
    return {
        f"p{q}_ms": round(ordered[ceil(len(ordered) * q / 100) - 1] * 1000, 4) for q in (50, 95, 99)
    } | {
        "seconds": round(sum(ordered), 4),
        "events_per_second": round(len(ordered) * batch * 100 / sum(ordered)),
    }


def workload(template, index):
    publish, review, correction = template["events"]
    events = [review] + [
        dict(correction if seen % 2 == 0 else publish, seen=seen) for seen in range(21, 120)
    ]
    return dict(template, run=f"test-{index}", events=events)


def run(root, limit, batch):
    project = root / "project"
    client = Vitryc.init(project)
    template = json.loads((project / "trace.json").read_text())
    contract = "publish-v1"
    pin = client.contract_pin(contract)
    tiers = {}
    gate_times = []
    ingest_times = []
    statuses = Counter()
    pending = []
    start = clock()
    for i in range(limit // 100):
        trace = workload(template, i)
        tick, expected = ((21, "unknown"), (118, "violation"), (119, "clear"))[i % 3]
        before = clock()
        outcome = client.gate(
            trace, contract=contract, pin=pin, run=trace["run"], at=20, known=tick
        )
        gate_times.append(clock() - before)
        require(
            outcome["status"] == expected and outcome["passed"] == (expected == "clear"), outcome
        )
        statuses[expected] += 1
        pending.append((trace, 0))
        if len(pending) < batch:
            continue
        before = clock()
        if batch == 1:
            result = [client.ingest(trace, contract=contract, expected_version=0)]
        else:
            result = client.ingest_batch(pending, contract=contract)
        ingest_times.append(clock() - before)
        require(
            result == [dict(run=row["run"], version=1, created=True) for row, _ in pending], result
        )
        pending.clear()
        count = (i + 1) * 100
        if count in (1000, 10000, 100000, 1000000):
            size = (project / "history.sqlite3").stat().st_size
            require(size * 3 < 2 * 1024**3, "Storage budget exceeded")
            tiers[count] = dict(
                runs=i + 1,
                elapsed_s=round(clock() - start, 3),
                status=dict(statuses),
                gate=summary(gate_times),
                ingest=summary(ingest_times, batch),
                db_bytes=size,
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
    steps = {}
    start = clock()
    checked = client.check_journal()
    steps["deep_check_s"] = round(clock() - start, 3)
    require(checked["runs"] == checked["versions"] == limit // 100, "Count mismatch")
    start = clock()
    with workspace.using(sdk.open_project(project)):
        backup = operations.backup(root / "snapshot")
    steps["backup_s"] = round(clock() - start, 3)
    require(backup["journal_pin"] == checked["journal_pin"], "Wrong snapshot")
    start = clock()
    restored = operations.restore(
        root / "snapshot",
        root / "copy",
        manifest_pin=backup["manifest_pin"],
        journal_pin=checked["journal_pin"],
    )
    steps["restore_s"] = round(clock() - start, 3)
    require(restored["versions"] == checked["versions"], "Restore count mismatch")
    copy = Vitryc(root / "copy")
    for i in (0, limit // 200, limit // 100 - 1):
        for tick, expected in ((21, "unknown"), (118, "violation"), (119, "clear")):
            require(
                copy.replay(f"test-{i}", version=1, at=20, known=tick)["status"] == expected,
                "Replay mismatch",
            )
    return dict(
        tiers=tiers,
        verified_recovery=steps,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        system=platform.system(),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        profile=f"publish-v1, 100 event versions per run, {batch} runs per SQLite commit, cumulative",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, choices=[1000, 10000, 100000, 1000000], default=10000)
    parser.add_argument("--batch", type=int, choices=(1, 10), default=1)
    args = parser.parse_args()
    require(
        platform.system() == "Linux" and shutil.disk_usage(".").free > 2 * 1024**3,
        "Requires Linux and 2 GiB free",
    )
    with TemporaryDirectory(dir=Path.cwd(), prefix=".vitryc-scale-") as folder:
        print(json.dumps(run(Path(folder), args.events, args.batch), indent=2))
