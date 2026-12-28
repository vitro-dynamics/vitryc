# Vitryc 0.25 · Diagnostic scorecard

**Use this for read-only review.** A percentage describes a set of graded answers. It is not a probability that the next answer is correct. No reference labels means no measured correctness, even when every claim has a decisive evidence verdict.

## Score a project

Start with [registered tasks](Tasks.md), not a raw `gate` invocation. Each task is one attempt. A single read transaction covers the whole named project; `known` limits each task to the prefix available then. Registration itself has no logical tick: use a project whose task IDs match the intended cohort, including unanswered attempts.

```sh
vitryc --project review scorecard --known 30 --summary
vitryc --project review scorecard --known 30 --template > grading.json
# Have a separate reviewer supply expected values in grading.json.
vitryc --project review scorecard --known 30 --references grading.json --summary
vitryc --project review scorecard --known 30 --references grading.json > report.json
```

The template contains IDs, versions, prefix pins and null labels. The adjudicator needs independent records, the question, contract, IDs and cutoff; withhold model responses and Vitryc verdicts. Change only `expected`: `clear` if the contract should pass, `violation` if it should fail, `null` if ungraded. Do not simply copy the agent's assertion or the gate result. For a negative claim, a correct reference of `violation` makes that claim correct. Labels are supplied, not authenticated. A different cutoff, roster or task prefix fails; later facts outside the cut do not change the old prefix. The CLI accepts 8 MiB of references. Do not put private reports in version control.

SDK: `client.tasks.reference_template(known=30)` and `client.tasks.scorecard(known=30, references=labels)`. Follow `review` IDs with `task playback ID --known 30 --version N`. The diagnostic categories indicate next checks, not causes. A conflict between the reference and a decisive finding deserves a review of the grade, time cut, contract and capture before blaming the model. For non-task cohorts, `vitryc.score_answers(rows)` accepts unique `id`, `model`, `outcome` (correct/wrong/ungraded/no_answer), `verdict` (established/refuted/unknown), `process` (bool or null) and `diagnostic` per row. No-answer rows require an unknown verdict. The caller owns the completeness of external cohorts.

| Metric | Numerator / denominator |
|---|---|
| Correctness | Correct / graded answers, excluding nonanswers and ungraded answers |
| Reference coverage | Graded / answered |
| Evidence coverage | Established or refuted / answered |
| Agreement among decided | Established / decisive verdicts; **not accuracy** |
| Detection | Independently wrong and refuted / all independently wrong, including deferred |
| Procedure | Passed / attempts with an independently supplied procedural label |

Missing denominators return `null` or “not measured.” `all_answer_bounds_pct` treats all ungraded answers first as wrong, then as correct. These are arithmetic bounds, not confidence intervals. Check false support and false refutations, not just detection. `confirmed_correct_per_attempt` credits only proven correct answers. Task records alone do not certify the procedure or the exact model input. Diagnostic commands never authorize actions.

## Archived replay vs new model attempts

[Reproducible scores](../reports/diagnostic-90/scores.json) · [pre-inference plan](Diagnostic-90-plan.md) · [scorer](../tools/model_checks/score.py). `make audit-diagnostics` verifies frozen outputs and regenerates scores without inference.

### Archived 15C invoice jobs

| Model | Answer correctness | Wrong detected | Procedure passed |
|---|---:|---:|---:|
| Qwen3-4B | 56/126 (44.44%) | 58/70 (82.86%) | 58/128 (45.31%) |
| Qwen3-14B | 110/128 (85.94%) | 17/18 (94.44%) | 48/128 (37.50%) |
| Combined | 166/254 (65.35%) | 75/88 (85.23%) | 106/256 (41.41%) |

Two capped attempts made no proposal. The available backend evidence decided 201/254 answers (79.13%). No wrong answer was established, and no correct answer was refuted. Thirteen wrong and 40 correct answers were deferred. The reference key was more complete than the observed evidence. [Delivery-stage diagnostics](Playback-89.md) distinguish 58 input contradictions, nine inbox omissions, eight delivery failures and 13 unavailable comparisons. These synthetic tasks share underlying invoices; they are not independent production samples.

### New five-domain local screen

The [generator and prompts](../tools/model_checks/diagnostic.py) were committed at `41579e1` before inference. New synthetic comparisons, not an independently held-out study. The two cached models each received six visible and six masked prompts per domain, greedy CPU, 12 tokens maximum. Pinned weights from [study 85](../tools/model_checks/inputs.json); Python 3.13, PyTorch 2.8.0+cpu and Transformers 4.57.3. [Qwen3-0.6B](../reports/diagnostic-90/small.jsonl) and [SmolLM2-360M-Instruct](../reports/diagnostic-90/smol.jsonl) each planned, started and finished 60 attempts. No failed, missing, refused, invalid, truncated or retried attempts. Timed attempts: 8.006 and 6.719 seconds, excluding startup/load; 246 generated tokens total, no hosted inference fees. Do not regenerate logs to audit.

| Domain | Qwen correct, visible | Smol correct, visible | Wrong answers flagged | Deferred, masked |
|---|---:|---:|---:|---:|
| Deployment | 3/6 | 3/6 | 6/6 | 12/12 |
| Software testing | 4/6 | 2/6 | 6/6 | 12/12 |
| Migration | 4/6 | 3/6 | 5/5 | 12/12 |
| Infrastructure | 4/6 | 2/6 | 6/6 | 12/12 |
| Logistics | 4/6 | 2/6 | 6/6 | 12/12 |

Visible factual correctness was 31/60 (51.67%). Neither model returned the required UNKNOWN even once when the number was absent. That is 60 unsupported assertions, **not** 60 known factual errors. Strict instruction accuracy was therefore 31/120 (25.83%). Best first intervention: a missing-measurement check before accepting a definitive answer. For visible inputs the gate and a direct comparison agreed; on masked inputs both deferred. The gate evaluates the measurement, not the prose: FAIL can be a correct answer. No evidence of superiority over the direct rule. These five templates test simple numerical decisions, not autonomous agents, real services or a model ranking. The [independent benchmark and paired pilot](Adoption-89.md) still require approved independent data, participants and a custodian.

## Release verification

231 host tests passed. All 68 prior reports reproduced. Offline installed-wheel checks passed on Python 3.9, 3.13 and 3.14, including signed-source and process interruption controls. The mixed-load numbers below apply only to the recorded Linux configuration.

## Storage and source coverage

**Passed: scoped local concurrency.** On an initialized local project, wrap a mixed workload in `with client.concurrent_journal():` and start and join all workers inside it. The owner opens a write-ahead log (WAL), retains a connection and lets same-process history readers bypass the writer queue. `synchronous=FULL` is unchanged. No implicit opt-in, no network filesystems, only one session owner; no parallel administrative edits, owner forks or file moves. Quiesce before exit. SQLite checkpoints on close and returns to rollback journaling. If interrupted, keep database and sidecars together, stop other clients, reopen and exit a session and verify the journal against an independent pin. Never delete sidecars by hand. Use verified backups; the backup converts its private copy to a single file even while the source is open. Use a maintained, patched SQLite. `python -B -m tools.check_soak --concurrent` repeats one bounded workload, not an SLA test.

| Same [89 schedule](Soak-89.md) | Worst write p99 | Worst replay p99 | Mixed replays | Result |
|---|---:|---:|---:|---|
| [Original queued rollback run](../reports/admission-89.json) | 826.84 ms | 487.81 ms | 2,889 | Missed both |
| [WAL prototype 1](../reports/diagnostic-90/storage/wal-1.json) | 284.50 ms | 34.59 ms | 21,863 | Missed writes |
| [WAL prototype 2](../reports/diagnostic-90/storage/wal-2.json) | 136.26 ms | 34.57 ms | 19,269 | Pass |
| [Final session 1](../reports/diagnostic-90/storage/anchored-1.json) | 65.63 ms | 1.85 ms | 13,289 | Pass |
| [Final session 2](../reports/diagnostic-90/storage/anchored-2.json) | 128.62 ms | 1.67 ms | 12,658 | Pass |

An early smoke test caught an unclosed harness reader that blocked shutdown. Explicit close fixed it. The first WAL prototype set journal mode without attaching the owner to the WAL. The final owner performs a real read and releases the snapshot so short-lived connections need not repeatedly close the log. Both final runs met all original budgets (250/100 ms p99, 128 MiB RSS, 15 s restore, 100 ms signed check). Each verified 1,452 versions and 48 restored replays. Elapsed 42.27 and 40.03 seconds on shared Linux, Python 3.13.18 and SQLite 3.55.0. Counts vary with closed-loop scheduling. A separate subprocess test exits abruptly after commit; restart preserved the acknowledged row. No claim of power-loss durability, sustained-hours behavior or distributed storage. PostgreSQL and cross-host coordination were not tested.

**Passed: disagreement detection with an independently supplied mirror.** [Content matching](Signed-sources.md#content-matching-025-opt-in) adds an opt-in signed comparison of ordered event contents to `--consume`, with same-count substitution, omitted tail, downgrade and reuse controls. It cannot establish that two records came from genuinely independent systems or that both did not omit the same event. Keep autonomous action disabled without operational assurance.
