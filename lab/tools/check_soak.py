"""Bounded local SDK journal workload. Run from the checkout: python -m tools.check_soak."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
import json
from math import ceil
from pathlib import Path
import platform
import resource
import secrets
import shutil
import signal
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import perf_counter as clock, time

from vitryc import Vitryc, operations, sdk, workspace

RUNS = 12
WRITERS = READERS = 2
WINDOW = 30
WINDOWS = 4
CONTRACT = "publish-v1"
BUDGET = dict(
    ingest_p99_ms=250, replay_p99_ms=100, peak_rss_kib=131072, restore_s=15, signed_p99_ms=100
)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def summary(samples):
    ordered = sorted(samples)
    return dict(count=len(ordered), max_ms=round(1000 * ordered[-1], 3)) | {
        f"p{q}_ms": round(1000 * ordered[ceil(q * len(ordered) / 100) - 1], 3) for q in (50, 95, 99)
    }


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def replay(client, run, version, early=False):
    expected = "unknown" if early else "clear" if version % 2 else "violation"
    before = clock()
    result = client.replay(run, version=version, at=20, known=21 if early else 25 + version)
    elapsed = clock() - before
    require(result["status"] == expected, (run, version, expected, result))
    return elapsed


def mixed(project, traces, template, start):
    publish, _, correction = template["events"]
    heads = [start] * RUNS
    started = []
    ready = Barrier(WRITERS + READERS + 1, action=lambda: started.append(clock()), timeout=10)
    stop = Event()

    def writer(worker):
        client = Vitryc(project)
        samples = []
        ready.wait()
        for v in range(start + 1, start + WINDOW + 1):
            for i in range(worker, RUNS, WRITERS):
                if stop.is_set():
                    raise RuntimeError("Interrupted writer")
                trace = traces[i]
                trace["events"].append(dict(publish if v % 2 else correction, seen=25 + v))
                before = clock()
                ack = client.ingest(trace, contract=CONTRACT, expected_version=v - 1)
                samples.append(clock() - before)
                require(ack == dict(run=trace["run"], version=v, created=True), ack)
                heads[i] = v  # Publish only after commit. Older versions remain readable.
                stop.wait(0.020)
        return samples

    def reader(worker):
        client = Vitryc(project)
        samples = []
        ready.wait()
        while not stop.is_set():
            n = len(samples)
            i = (n + n // RUNS + worker * (RUNS // READERS)) % RUNS
            latest = heads[i]
            version = max(1, latest - 10) if n % 3 == 1 else latest
            samples.append(replay(client, traces[i]["run"], version, early=n % 3 == 2))
            stop.wait(0.005)
        return samples

    with ThreadPoolExecutor(max_workers=WRITERS + READERS) as pool:
        writers = [pool.submit(writer, w) for w in range(WRITERS)]
        readers = [pool.submit(reader, r) for r in range(READERS)]
        try:
            ready.wait()
            writes = [s for job in writers for s in job.result()]
        finally:
            stop.set()
        per_reader = [job.result() for job in readers]
        seconds = clock() - started[0]
    require(all(per_reader) and heads == [start + WINDOW] * RUNS, "Incomplete workload")
    reads = [s for samples in per_reader for s in samples]
    db = project / "history.sqlite3"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        count, size = conn.execute("SELECT count(*), sum(length(document)) FROM history").fetchone()
    require(count == RUNS * (start + WINDOW), "Missing versions")
    return dict(
        versions_per_run=start + WINDOW,
        seconds=round(seconds, 4),
        ingest=summary(writes),
        replay=summary(reads),
        commits_per_s=round(len(writes) / seconds, 2),
        replays_per_s=round(len(reads) / seconds, 2),
        document_bytes=size,  # ASCII fixture
        db_bytes=db.stat().st_size,
        peak_rss_kib=peak(),
    )


def recovery(root, client, traces):
    before = clock()
    checked = client.check_journal()
    deep = clock() - before
    end = 1 + WINDOW * WINDOWS
    require(checked["runs"] == RUNS and checked["versions"] == RUNS * end, checked)
    before = clock()
    with workspace.using(sdk.open_project(root / "project")):
        snapshot = operations.backup(root / "backup")
    backup = clock() - before
    require(snapshot["journal_pin"] == checked["journal_pin"], "Snapshot drift")
    before = clock()
    restored = operations.restore(
        root / "backup",
        root / "copy",
        manifest_pin=snapshot["manifest_pin"],
        journal_pin=checked["journal_pin"],
    )
    restore = clock() - before
    require(all(restored[k] == v for k, v in checked.items()), "Restore mismatch")
    copy = Vitryc(root / "copy")
    for trace in traces:
        replay(copy, trace["run"], 1)
        replay(copy, trace["run"], end - 1)
        replay(copy, trace["run"], end)
        replay(copy, trace["run"], end, early=True)
    return dict(
        **checked,
        deep_check_s=round(deep, 4),
        backup_s=round(backup, 4),
        restore_s=round(restore, 4),
        restored_replays=4 * RUNS,
    )


def signed(root, client, template):
    # Re-verify a fixed cut. Do not measure key generation or upstream signing.
    scope = dict(
        run=template["run"],
        model=template["model"],
        contract=CONTRACT,
        pin=client.contract_pin(CONTRACT),
        at=20,
        known=25,
        challenge=secrets.token_hex(32),
    )
    allowed = root / "allowed"
    sources = {}
    issuers = {}
    now = int(time())
    with allowed.open("x") as out:
        for event in template["events"][:2]:
            agent = event["agent"]
            key = root / agent
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True, timeout=5
            )
            out.write(agent + " " + key.with_suffix(".pub").read_text())
            issuers[agent] = dict(signer=agent, last=1, previous=None)
            namespace = "vitryc-source-v1"
            raw = json.dumps(
                dict(
                    format=namespace,
                    scope=scope,
                    agent=agent,
                    signer=agent,
                    issued=now,
                    closed=True,
                    last=1,
                    records=[dict(sequence=1, event=event)],
                )
            ).encode()
            signature = root / (agent + ".sig")
            signature.write_bytes(
                subprocess.run(
                    ["ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", namespace],
                    input=raw,
                    capture_output=True,
                    check=True,
                    timeout=5,
                ).stdout
            )
            sources[agent] = raw, signature
    request = dict(scope=scope, issuers=issuers)
    samples = []
    start = clock()
    for _ in range(200):
        before = clock()
        result = client.signed_gate(
            request=request, sources=sources, allowed_signers=allowed, now=now, max_age=60
        )
        samples.append(clock() - before)
        require(result["status"] == "clear" and result["passed"], result)
    return dict(**summary(samples), decisions_per_s=round(len(samples) / (clock() - start), 2))


def run(root, *, concurrent=False):
    start = clock()
    project = root / "project"
    client = Vitryc.init(project)
    template = json.loads((project / "trace.json").read_text())
    traces = [dict(template, run=f"soak-{i}", events=template["events"][:2]) for i in range(RUNS)]
    client.ingest_batch([(trace, 0) for trace in traces], contract=CONTRACT)
    initial = dict(db_bytes=(project / "history.sqlite3").stat().st_size, peak_rss_kib=peak())
    with client.concurrent_journal() if concurrent else nullcontext():
        windows = []
        for i in range(WINDOWS):
            window = mixed(project, traces, template, 1 + i * WINDOW)
            window["sidecar_bytes"] = sum(
                p.stat().st_size for p in project.glob("history.sqlite3-*")
            )
            windows.append(window)
        recovered = recovery(root, client, traces)
    require(
        client.check_journal()["journal_pin"] == recovered["journal_pin"], "State changed on close"
    )
    verification = signed(root, client, template)
    observed = dict(
        ingest_p99_ms=max(w["ingest"]["p99_ms"] for w in windows),
        replay_p99_ms=max(w["replay"]["p99_ms"] for w in windows),
        peak_rss_kib=peak(),
        restore_s=recovered["restore_s"],
        signed_p99_ms=verification["p99_ms"],
    )
    return dict(
        concurrent=concurrent,
        system=platform.system(),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        runs=RUNS,
        writers=WRITERS,
        readers=READERS,
        initial=initial,
        windows=windows,
        recovery=recovered,
        signed_gate=verification,
        budget=BUDGET,
        observed=observed,
        over_budget=[k for k in BUDGET if observed[k] > BUDGET[k]],
        final_tree_bytes=sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        total_s=round(clock() - start, 4),
    )


def timeout(*_):
    raise TimeoutError("Local workload exceeded 145 seconds")


if __name__ == "__main__":
    require(
        platform.system() == "Linux" and shutil.disk_usage(".").free > 1024**3,
        "Requires Linux and 1 GiB free locally",
    )
    require(shutil.which("ssh-keygen"), "Requires OpenSSH ssh-keygen")
    # Three main files (live, snapshot, restore), plus rollback journal headroom.
    resource.setrlimit(resource.RLIMIT_FSIZE, (224 * 1024**2, 224 * 1024**2))
    signal.signal(signal.SIGALRM, timeout)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--concurrent",
        action="store_true",
        help="Hold a concurrent SDK journal open around mixed work and backup",
    )
    args = parser.parse_args()
    signal.alarm(145)
    with TemporaryDirectory(dir=Path.cwd(), prefix=".vitryc-soak-") as folder:
        print(json.dumps(run(Path(folder), concurrent=args.concurrent), indent=2))
