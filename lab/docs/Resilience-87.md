# 87 · What survives an interrupted write?

**Decision:** the private preview passed the defined local SQLite checks after fixes. This supports a read-only shadow pilot on a trusted workstation, not unattended action approval.

[Acceptance criteria](Resilience-87-plan.md) · [Harness](../tools/check_resilience.py) · [Baseline](../reports/resilience-87-before.json) · [After fixes](../reports/resilience-87.json) · [Recovery runbook](Journal-recovery.md)

Baseline application `6f437f0`, plan `b1cad13`, baseline harness and report `1b2cd42`, first fixes `5aee807`. Baseline and final source runs on Linux, local disk (not tmpfs), CPython 3.13.18, SQLite 3.55.0. A first harness run expected the example trace in a restored project. It is not backup data. The harness was corrected to compare against the original independent fixture and rerun before modifying application code. The final report additionally exercises a wrong manifest pin and the explicit recovery command; baseline used a writable SQLite connection to permit rollback.

| Check | Baseline | After |
| --- | --- | --- |
| 4 races × 8 spawned writers | 4 winners and 28 version conflicts | Same. Each committed answer matched the winner and replayed. |
| Kill after first insert with dirty pages on disk | Read-only open blocked. SQLite recovered the original prefix on writable open. | Explicit offline recovery validated the original prefix. No partial batch. |
| Kill after commit, before caller acknowledgement | Both rows survived; stale retry refused twice. | Same. Reconciled both original documents. |
| Real SQLite page limit, later insert in a batch | SQLITE_FULL, no partial rows | Same; successful full retry after removing quota. |
| Simulated ENOSPC during manifest write | Clean failure | Clean failure; no requested snapshot remained. |
| Backup during paused transaction | 2 versions in snapshot vs 4 after commit | Same. Review and runtime checkpoint survived. |
| Kill restore during final validation | **Openable before verification** | No usable project. Private working files may remain. |
| Valid document under another run key | **Load, latest and SDK replay accepted it**; deep check and append rejected | All five reject. |
| Registry edited after opening project | **Backup and ingest accepted stale definitions** | Both reject. Reopen and recheck reviewed rules. |
| Zero-length journal | Rejected on deep check | Rejected. A missing file still requires an expected pin to distinguish loss from a new project. |

The writer tests pause the real Vitryc transaction at `_append` or after `save_many` returns and kill only the spawned test process. Dirty spill requires both a changed main file and a nontrivial SQLite rollback journal. The storage test reduces `max_page_count` on the actual connection, checks SQLite’s error, and requires the first insert to have succeeded. This is not an OS-level exhausted disk. No downtime, throughput, power-loss, hostile storage or failover claims are supported.

## Additional controls after baseline

`doctor` and `backup` now return a logical journal pin. `restore` verifies staged bytes, accepts external manifest and journal pins, and publishes the project entry point last. [Checkpoint regression cases](../tests/journal/test_checkpoint.py) cover a valid older cut, changed valid document, deleted database, changed definitions, changed approval rows, review notes, harmless registry reformatting and a locked backup. The standalone comparator agreed in both directions on old vs new state with Unicode review content and a policy approval. One 0.21 wheel-created publish example survived 0.21 → 0.22 → 0.21 snapshot restore with the same logical pin throughout. This is not an all-version migration matrix.

The offline wheel tests including process faults passed separately on Linux with Python/SQLite **3.9.25/3.50.4**, **3.13.18/3.55.0**, and **3.14.4/3.46.1**. These are interpreter variations on the same host, not independent deployment targets. The full host suite passed 208 tests; the container suite skipped 27 optional cases. Podman reported a rootless network cleanup permission warning; no matching test container remained. The network-disabled pilot smoke passed.

```sh
make audit-resilience                        # source, local writable checkout
make release-check RELEASE_FLAGS=--resilience # installed wheel, POSIX only
```

Next tests: crash between registry-file publication and approval-row commit, real filesystem ENOSPC on dedicated storage, long-running workloads with bounded recovery time, installation OS and power-loss tests. Keep the independent receipt store and evidence authority outside the agent’s control.
