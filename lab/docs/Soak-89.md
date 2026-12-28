# 89 · Mixed SDK journal load

**The local journal missed both interactive latency budgets.** The recorded run completed every update and replay without a retry, and the restored journal matched the original. That is not evidence for a latency-sensitive service. Keep SQLite for the local shadow pilot; separate ingestion from interactive review when stalls matter.

[Harness](../tools/check_soak.py) · [Recorded JSON](../reports/soak-89.json) · [Single-writer scale](Validation-88.md) · [Crash tests](Resilience-87.md)

## Reproduce

From the source checkout on Linux with Python 3.9+, local disk (1 GiB free) and OpenSSH `ssh-keygen` with `-Y` support:

```sh
python -B -m tools.check_soak
```

The harness creates a private temporary directory under the checkout, including disposable signing keys. No existing project, server, network, models or production data. A 145 s alarm, fixed iteration counts and 224 MiB per-file limit bound the exercise. A failed SDK call, missing version, wrong answer or pin mismatch raises rather than producing a complete report. A complete report can **fail** a performance target: check `over_budget`, not just the exit code. Times and pins vary between runs.

Recorded on the shared Linux host (ext4, CPython 3.13.18, SQLite 3.55.0), source worktree based on `5a754ab`, not a packaged release. The budgets in the harness are engineering screens chosen before the measured run, not customer requirements. During harness development an unpaced 32-run, two-update smoke attempt hit `database is locked` at `BEGIN IMMEDIATE`; a second completed with just two reader calls. Those exploratory attempts are **not** in the table. The measured profile deliberately adds writer think time and uses fewer runs to bound duration. Do not infer a zero busy-error rate under saturation.

## Workload and outcome

One process, four threads with separate SDK clients against one `publish-v1` project. Seed 12 runs at version 1 in one untimed batch. Two writers each own six disjoint runs and commit one full trace per call, passing the last acknowledged version. Each update adds one later observation alternating the artifact between wrong and right. Two readers rotate among acknowledged versions, ten versions back (floored at 1), and the early knowledge cutoff. Check every acknowledgement and every replay against the fixture's parity or expected unknown. No same-run writer races here; see the crash tests for version conflicts.

Four consecutive windows of 30 updates per run, synchronized start, 20 ms pause after each write and 5 ms after each read. Closed loop: a stalled client sends less work. Window rates include pauses and draining readers; nearest-rank SDK latencies exclude pauses. Workers restart and the harness counts documents between windows. Not an open-loop arrival test, a sustained-hours test, or a measurement of lock time alone.

| Versions/run at end | Seconds | Writes/s | Reads/s | Ingest p50 / p95 / p99 ms | Replay p50 / p95 / p99 ms | DB MiB | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 31 | 20.01 | 17.99 | 9.79 | 58.8 / 109.5 / 936.5 | 34.1 / 1029.9 / 3131.2 | 1.25 | 22.75 |
| 61 | 15.12 | 23.81 | 28.31 | 59.5 / 88.9 / 115.8 | 34.0 / 329.4 / 1130.1 | 3.94 | 23.79 |
| 91 | 16.49 | 21.84 | 19.17 | 57.8 / 96.4 / 570.6 | 34.5 / 529.8 / 1630.7 | 8.11 | 25.79 |
| 121 | 17.17 | 20.97 | 20.73 | 65.0 / 103.0 / 368.2 | 34.9 / 430.2 / 1330.8 | 13.74 | 25.79 |

- **1,440 individual commits and 1,296 concurrent replay calls in 68.79 s.** Worst-window p99 ingest **936 ms** (250 ms budget, missed in three windows), replay **3,131 ms** (100 ms, missed in all four). Longest replay 5.00 s. Small tails: just 196–428 reads per window. Timing includes Python scheduling, validation, connection setup, SQLite waits and shared disk load; no controlled attribution or monotonic slowdown demonstrated.
- **Growth:** database from 24 KiB to 14,405,632 bytes; 13,375,082 bytes of compact documents. Each run ends with 122 observations, but stores `2 + … + 122 = 7,502` observation occurrences across versions. With one fixed-size addition per version this component grows quadratically until the graph/document limits. Switching database engines alone would not remove it. Final tree with backup and restore: 43,221,815 bytes. Process high-water RSS from 21,244 KiB after seeding to **28,388 KiB** overall (budget 131,072 KiB); includes fixture and timing arrays, excludes subprocesses and OS file cache. Not a leak test.
- **Quiescent recovery:** deep check 0.419 s, verified backup 0.528 s, fresh restore with manifest and independently supplied pre-backup journal pin **0.440 s** (15 s restore-only budget). All 1,452 versions across 12 runs verified; 48 restored replays spanning first, penultimate, latest and early cutoff matched. No reviews in this fixture. Same-disk copy, not disaster recovery, failover or concurrent backup.
- **Separate signed-source path:** 200 sequential `signed_gate` calls on the same synthetic clear cut, two Ed25519 issuers with one record each, fixed verifier time. **100.0 decisions/s**, p50 / p95 / p99 **7.9 / 16.6 / 17.4 ms** (p99 budget 100 ms). Includes OpenSSH verification; excludes signing, key generation, collection, challenge consumption, persistence and mixed-load contention. Not 200 distinct authorizations. Total harness time 72.33 s.

## Follow-up: bounded admission, same harness

[Second run](../reports/admission-89.json) after adding an in-process FIFO for archive latest/version lookups and compare-and-append. Each resolved DB path admits one of up to 32 calls at a time; a full queue raises BlockingIOError and an admission wait over five seconds raises TimeoutError. These bound queuing only, not validation, SQLite lock waits or disk service. Other processes and other APIs, including task writes and full scans, still use SQLite arbitration. Do not retry in a tight loop; reconcile after a lost acknowledgement and apply backpressure upstream. The first report above is the pre-queue baseline. Running the current harness exercises the new scheduling.

Worst-window p99 replay was 487.8 ms vs 3,131.2 ms; ingest 826.8 ms vs 936.5 ms. **Both still failed**. Total elapsed time increased from 72.33 s to 111.12 s; the closed-loop readers do different amounts of work and the host is shared. Do not infer a general throughput gain or attribute the change solely to the queue. Final restore 0.432 s, all 1,452 versions verified and 48 sampled replays matched. The queue is for bounded admission rather than an SLA. Longer randomized trials with fixed offered load, monitoring of queue delay, and an operator-approved backend test are still required.

## Storage decision

1. **Keep the local default.** The current [archive](../vitryc/journal/archive.py) opens connections per call, uses `synchronous=FULL` and `BEGIN IMMEDIATE`, and checks the prior version and prefix inside the write transaction. First compare the same workload with a bounded single-writer queue, small time-limited batches and then SQLite WAL separately. Include queue wait in acknowledgement latency, track busy errors, checkpoint stalls and sidecar growth, and repeat backup, read-only open and interrupted-write tests. WAL still has one writer. None of these alternatives was measured here. For storage growth, consider periodic full checkpoints plus immutable deltas only if reconstruction and logical pin parity can be proved.
2. **Extract operations, not a SQL wrapper, if another backend is warranted.** Keep contract binding, canonical document validation, prefix rules and replay shared. Put atomic compare-and-append of distinct runs, exact-version/latest reads, ordered snapshot iteration including reviews and approvals, and consistent export behind a journal boundary. Preserve stale-version rejection, identical-document no-op and all-or-nothing batches. [Reviews](../vitryc/journal/reviews.py), [checkpoint](../vitryc/journal/checkpoint.py), governance and [recovery](../vitryc/journal/operations.py) currently depend on SQLite triggers, metadata, ordering, backup APIs and local paths; substituting a connection object is insufficient. Keep the separate authorization store out of this scope.
3. **PostgreSQL is a plausible multi-host candidate, not a tested upgrade.** Its snapshot reads and independent row locks could help disjoint runs. Prototype a unique `(project, run, version)` history key and transactionally created per-run head rows locked in stable batch order, including the first insert; recheck expected versions and policy identity under lock. A lock on a missing history row is insufficient. Use one repeatable-read cut for ordered logical export, preserve timestamp/text and ordering conventions for pin parity, and coordinate registry publication with that cut. Require migration/rollback, cross-backend replay and pin checks, simultaneous creators, stale batches, lost acknowledgements, restart and restore drills before adoption. Budget for a driver, pool, network, access control and managed backups. No PostgreSQL service was started or benchmarked; no speedup, portability or failover claim.
