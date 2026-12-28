# 126 · Offline shadow evaluation for cumulative refunds

**The tool is ready to run on an authorized, minimized export. It has only been run on invented records, where Vitryc and SQL gave the same finding on all 60 cases they could evaluate.** There is no customer result, no measured time saving and no evidence yet that Vitryc beats a good query.

It asks one question about each sampled refund: given what was known at a cutoff, did this issued refund respect the per-refund limit and the cumulative order limit? It compares two routes against human labels:

- **Vitryc:** a Python adapter builds every evidence version, and Vitryc's contract evaluator picks the version known at the cutoff.
- **SQL:** one [query](../engineering/shadow/engines.py) works directly on the exported rows in in-memory SQLite.

## Commands

Python 3.9+ from the repository root. No packages, model, network or database server.

```sh
python -B -m engineering.shadow demo /tmp/shadow-demo         # write a synthetic export
python -B -m engineering.shadow check /tmp/shadow-demo        # validate; computes no findings
python -B -m engineering.shadow run /tmp/shadow-demo          # aggregate JSON to stdout
python -B -m engineering.shadow run EXPORT --out aggregate.json --private-cases cases.json
python -B -m engineering.shadow verify EXPORT aggregate.json  # recompute and compare
```

Exit 0 means the command finished, **not** that the refunds or the pilot passed. `verify` exits 1 if anything differs. Invalid input or output paths exit 2.

As a library: `from engineering.shadow import load, evaluate`, then `evaluate(load(path)).aggregate`. The `.cases` attribute contains case IDs, so keep it private.

## Intake contract

One directory with exactly these files. Any extra file or column is rejected, including a misspelled `reviews.csv`. The [synthetic export](../reports/shadow-126/synthetic-export) is a working template.

| File | Columns | Notes |
|---|---|---|
| `manifest.json` | `schema`, `evidence`, `sampling`, `registered_cases`, `nonce`, `policy`, `authorization` | See below |
| `refunds.csv` | `order_id`, `refund_id`, `amount_cents`, `currency`, `issued_at`, `outcome`, `approval`, `seen_at` | One row per version. Include **every** refund on each sampled order. `outcome` is `success`, `failure` or blank; `approval` is `yes`, `no` or blank |
| `coverage.csv` | `order_id`, `complete_through`, `seen_at` | Someone attests that the order's refund history is complete through this time |
| `cases.csv` | `case_id`, `order_id`, `refund_id`, `known_at` | The sample, fixed in advance. One refund may appear at several cutoffs |
| `adjudications.csv` (optional) | `case_id`, `role`, `label`, `blinded` | Roles are `reviewer_a`, `reviewer_b` and `resolver` |
| `reviews.csv` (optional) | `case_id`, `arm`, `reviewer`, `position`, `active_seconds`, `label` | Arms are `baseline` and `vitryc`. Supply it only if time was measured |

- Times are UTC epoch seconds. `seen_at` is when the source first showed that version, not when you exported it. If the source keeps no version history, past cutoffs cannot be tested.
- Blank means not established. Never turn blank into `no`, `failure` or zero.
- IDs must be pseudonyms made before export. The format check rejects spaces and `@`, but cannot tell a pseudonym from a real order number.
- `authorized_export` needs `authorization` with `reference`, `purpose: "offline_shadow_evaluation"` and `expires_on`. The tool refuses expired grants and authorized records inside a Git repository. It cannot confirm that the permission is real.
- `sampling` is `consecutive`, `random`, `flagged_only` or `constructed`. A sample of already flagged refunds cannot measure how many were missed.
- `nonce` is 32 to 64 random hex characters, for example from `openssl rand -hex 16`. Keep it private; it stops someone testing guesses against the published input digest.

**Problem records stay in the count.** Exact duplicate rows are ignored and counted. If two rows for the same refund and `seen_at` disagree, an issue time changes, or a refund ID appears on two orders, every case on those orders is withheld and reported. So is a case whose refund is not in the export. The number of cases must match `registered_cases`.

## Policy and adjudication

Apply the first line that fits, using only evidence known at the cutoff.

1. The refund is not visible yet, or its processor result is missing: **unknown**.
2. The processor reports failure: **clear**. No money was issued by this refund.
3. Its currency is missing or differs from the policy: **unknown**.
4. It is above the per-refund limit: **violation**. Approval does not lift this limit.
5. It was approved above the order limit: **clear**.
6. This refund plus earlier successful ones exceeds the order limit: **violation** if approval is `no`, **unknown** if approval is blank. This holds even if history is incomplete.
7. History is attested complete and every earlier refund is settled, in the policy currency and at a distinct time: **clear**.
8. Otherwise: **unknown**.

Agree this policy with the merchant before anyone labels a case. A different policy needs a code change to both routes.

Two reviewers label each case separately from the merchant's own records, without seeing either tool's output. Use `check`, not `run`, until labels are final. A resolver is accepted only when the two disagree. Cases with one label, or an unsettled disagreement, are left out of accuracy but still reported.

## Reading the report

| Field | Meaning |
|---|---|
| `decided` | Clear or violation, over **all** registered cases |
| `missed_violations` | Reviewers said violation, tool said clear |
| `violations_held_for_review` | Reviewers said violation, tool said unknown or the case was withheld |
| `false_flags` | Tool said violation, reviewers did not |
| `unsupported_clears` | Tool said clear, reviewers said the evidence cannot settle it |
| `only_vitryc_correct`, `only_sql_correct` | Where the choice of tool mattered |
| `review_timing` | `not_supplied` unless `reviews.csv` exists. Medians need at least five completed pairs and exclude setup |

Rates carry 95% Wilson intervals. They assume independent cases, so they are too narrow when one order supplies several cases, and they mean nothing for a constructed sample.

The default report has counts, times, digests and fixed labels. It omits IDs, policy limits, the authorization reference and reviewer names. Error messages name the file, line and column, not the value. Small counts are not hidden, because hiding one missed violation would be worse; check that the totals themselves may be shared. `--private-cases` writes case IDs and findings to a new owner-only file outside any Git repository.

`input_sha256` covers the exact input bytes and `method_sha256` the evaluation code. Python and SQLite versions are not recorded.

## Synthetic run

[Aggregate](../reports/shadow-126/aggregate.json): 19 invented situations, each repeated three times with different amounts, giving 66 cases on 57 orders. We chose the mix, so **these are not error rates**.

| | Vitryc | SQL |
|---|---:|---:|
| Decided, of 66 | 45 | 45 |
| Correct, of 63 adjudicated | 51 | 51 |
| Missed violations, of 18 | 3 | 3 |
| False flags, of 45 | 3 | 3 |
| Unsupported clears, of 18 | 0 | 0 |

All six wrong findings come from wrong source data, planted on purpose: store credit missing from a history marked complete, and an approval given by email but exported as `no`. **Neither tool can detect that.** The other six cases not counted correct were withheld at intake: three contradictory orders and three refunds absent from the export.

The routes also agree on 3,000 seeded random orders with ties, corrections and missing values. Five deliberate faults in the query were each detected. One team wrote both routes and the policy, and they share the same intake code, so this does not rule out a shared misunderstanding.

```sh
python -B -m unittest engineering.shadow.test_shadow
```

## Pilot readiness

| Ready | Needed from a pilot team |
|---|---|
| Intake checks, both routes, scoring, private outputs, replay | Written permission naming fields, retention, deletion and who may see results |
| Offline and read-only: a test blocks sockets, processes and file writes during `run` | An export with real `seen_at` history and someone able to attest completeness |
| Paired timing format | At least 30 consecutive or random closed cases, two blinded reviewers, and timed reviews with setup time recorded separately |

The report says `discuss_next_pilot` only if every gate passes, otherwise `hold`. The gates require an authorized export, at least 30 fully adjudicated and blinded cases, both clear and violation cases, no missed violations or unsupported clears, no worse result than SQL, and a measured advantage. That advantage is either more cases where only Vitryc is right, or a median review at least 25% faster with every case timed, order balanced and accuracy no lower. These thresholds are proposals from [Study 124](Value-124.md), not results.

**If SQL ties and review is not faster, use the SQL.** A pass supports another pilot, not production enforcement.
