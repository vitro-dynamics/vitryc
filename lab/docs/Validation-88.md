# Vitryc 0.23 · production evidence and residual risk

**Decision: use for a controlled, read-only comparison with existing review. Do not independently authorize actions.** Baseline `4d35816`; [acceptance plan](Validation-88-plan.md) committed at `caa8399`. Local Linux workstation; no customer traffic, external actions, new model inference or independent organizational audit.

## Release scorecard

| Area | Demonstrated | Still at risk / next acceptance test |
| --- | --- | --- |
| [Signed sources](Signed-sources.md) | Two separate OpenSSH fixture identities, scoped closures, consecutive records, prior-prefix checks and host-selected counts. Three valid findings; 25 invalid packages rejected. | **False clear** when the signer hides the last correction and the host independently expects the same wrong count. Require an independently operated count/close authority, controlled keys, reliable clocks and one-time challenge management before enforcement. |
| [Integer mathematics](Integer-order.md) | All 676 previous avoidable deferrals resolved on the original 7,960 inputs under the new explicit integer semantics. | Not for general arithmetic, arbitrary policy graphs or missing real-world event existence. Existing histories are unchanged. |
| Independent verification | Separate Node BigInt algorithm matched 8,142/8,142 decisions. The standalone journal comparator and fixed exact-answer comparator remain separate. | Not an independently staffed audit. No second implementation yet for the full graph, issuer trust or time-selection semantics. |
| Local throughput | Two one-million-event workloads completed with expected decisions and validated backups/restores. Batching increased observed ingestion throughput 4.43×. | Single writer, bounded single-version workflows, no models or signature checks on this path. No soak, steady-state SLA, multi-host storage, high contention or tail-latency budget established. |
| [Answer replay](../reports/invoices-88.json) | On 2,560 archived model proposals, the checker flagged all 468 errors with all relevant reference values. An equal-information comparison matched every result. | Retrospective, artificial tasks, correlated outputs, all invoice-domain. No superiority over simple comparison or measured accuracy on unseen customer tasks. |
| [Journal continuity](Journal-recovery.md#batch-ingestion-and-continuity) | A pinned prior cut may be extended; removal, older replacement, edited rows and policy changes are rejected. A stale batch member rolls back every insert. | No proof of uninterrupted custody between checks. Approval still spans two resources. Test power loss and interrupted policy installation on dedicated storage. |

## 1 · What a valid signature does not establish

[Harness](../tools/check_sources.py) · [results](../reports/coverage-88.json). Host scope includes the expected contract pin, run, model, cutoffs and fresh challenge. Each authority signs a full prefix for this scope. With the correct independently expected last position, a missing final observation fails before evaluation. A signed empty CI closure yielded unknown instead of treating lack of evidence as a pass. When the signed registry stream included its correction, the result changed from clear to violation. A separate control made the host's expected count wrong as well. The visible stream was internally consistent and passed. This is a **failed trust premise**, not proof that the complete real-world event stream is known. If no independent terminal position is available, route to manual review.

## 2 · What changed mathematically

[Results](../reports/orders-88.json) · [old results](Assurance-86.md). Each selected input has a set of possible answers under all permitted completions. In v86, 360 always-true and 316 always-false formulas were deferred. The new profile returns 1,257 clear, 1,106 violation and 5,597 genuinely ambiguous on the same cases. The previous evaluator and pinned graph semantics remain available. The existing mutation checks still detect 11/11 isolated changes; those mutations target **legacy** logic. Node exercised a different enumeration method and four invalid-wire controls, not the entire production parser.

## 3 · Performance on local storage

[Generator and timings](../tools/measure_scale.py) · [one run per transaction](../reports/scale-88-single.json) · [ten runs per transaction](../reports/scale-88-batch.json).

Both runs used Python 3.13.18 and SQLite 3.55.0 with FULL synchronization, timed on the shared local workstation. Cumulative checkpoints within each run, not independently randomized trials. 100 event versions per workflow: one review and 99 observations of the publication, alternating approved and corrected values. Each run ID was new. Each test stored one graph version per run; **not** one million independent agent runs, or one million writes to the same history. The SDK `gate` was timed separately from `ingest` / `ingest_batch`. Throughput counts input event versions divided by time inside ingestion, excluding gate calls and generation. Latency is wall time **per submitted transaction**, not per event. The first batched tier has only one transaction.

| Cumulative events | Single ingest events/s | Batch of ten events/s |
| ---: | ---: | ---: |
| 1,000 | 5,449 | 16,185 |
| 10,000 | 6,074 | 22,358 |
| 100,000 | 6,159 | 22,536 |
| 1,000,000 | 5,370 | 23,792 |

| Full workload | Single | Batch of ten runs |
| --- | ---: | ---: |
| SDK ingestion time | 186.22 s | 42.03 s |
| Ingestion p50 / p95 / p99 per commit | 16.27 / 26.67 / 41.06 ms | 41.12 / 56.29 / 82.51 ms |
| Gate p50 / p95 / p99 per 100-event run | 0.61 / 1.00 / 1.14 ms | 0.47 / 0.78 / 0.95 ms |
| Generate, gate and ingest | 193.20 s | 47.60 s |
| Database size | 164,139,008 bytes | 164,139,008 bytes |
| Peak process RSS including validation | 26,576 KiB | 25,644 KiB |
| Full validation / backup / restore | 11.82 / 6.08 / 5.30 s | 5.42 / 5.04 / 4.43 s |

Both runs produced 3,333 clear, 3,333 violation and 3,334 unknown decisions. All 10,000 versions per journal passed deep checks and exact-state recovery, plus nine sampled replay queries. Different CPU and storage load can affect the results. A preliminary batch trial before snapshotting adapter output took 42.37 s of ingestion; the table reports the final implementation with the defensive copy. Neither test includes waiting to fill a batch. Use single commits when individual acknowledgement latency matters. Do not infer that batching reduced gate latency or recovery duration. Next: repeat under simultaneous readers, writer contention, a signed-source workload, repeated version growth and a sustained run with explicit time and memory budgets.

## 4 · Retrospective answer replay

[Original 15A study](../research/experiments/ghost-15a/report.md) · [new checker](../tools/check_invoices.py) · [per-family results](../reports/invoices-88.json). Archived tasks came from 80 invoices with variants per model. The checker matches `probe=0` proposals to exact displayed inputs, verifies archive checksums, decodes source/status aliases and column order, selects a table action or the instructed abstention, computes gross less prior payment, and binds all five fields for exact comparison. Only after generating both sets of decisions does it consult the original per-case reference labels. This is **not a new holdout**: prior aggregate results were known and the adapter was written with the fixture format in view. The expected answers derive from the same simulated task as the prompts. No trial was rerun or filtered for model performance.

| Model | Original answers | Correct cleared | Wrong flagged | Wrong action | Wrong amount | Both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-4B | 1,280 | 986 | 294 | 285 | 10 | 1 |
| Qwen3-14B | 1,280 | 1,106 | 174 | 162 | 15 | 3 |
| Total | 2,560 | 2,092 | 468 | 447 | 25 | 4 |

90 proposals used the explicit `abstain` action; that answer can itself be right or wrong. It is distinct from Vitryc returning unknown. All cases had fully computable references. There were no false clears, false violations or deferrals on this complete-information set. A direct equality comparison on the same parsed reference values agreed 2,560/2,560. The domain adapter, not the general engine, computes what the invoice requires.

**Secondary missing-data controls** added after the initial replay: keep the exact model replies; hide just one reference field. Without the reference action only 25/468 wrong replies were flagged, 443 deferred. Without the reference amount 447 were flagged, 21 deferred. All 2,092 correct answers deferred in either condition. These are simulated input losses, not additional model attempts. No unavailable comparison became an unsupported clear. In the separate [15C replay](Agent-answers.md), the available records were already incomplete: 75/88 errors flagged, 13 deferred; 40 correct proposals deferred. Do not pool these studies. A real deployment needs an approved, prospective evaluation with independently adjudicated outcomes, non-payment domains, comparison to existing review, time spent on unnecessary holds and prespecified error budgets.

## Reproduce

```sh
make audit-validation   # current profile, source checks, archived invoices and prior agent sessions
make audit-math         # unchanged v86 references and mutations
make release-check RELEASE_FLAGS="--resilience --sources"
# Linux, 2 GiB free, temporary local directories; run separately
python3 -B -m tools.measure_scale --events 1000000
python3 -B -m tools.measure_scale --events 1000000 --batch 10
```

Release checks passed in isolated installed wheels on Linux CPython 3.9.25 / 3.13.18 / 3.14.4 including POSIX process loss and signed sources. Host suite 213 tests passed and 68 workbench reports reproduced. Container suite 213 tests with 27 optional skips and a passing isolated pilot smoke. Rootless Podman logged a network cleanup permission warning; no matching test container remained. No other OS, dedicated customer installation, SLA or release signing was tested.
