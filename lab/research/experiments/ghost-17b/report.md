# Argus 17B | Text-only probes: counting changes did most of the work

Private retrospective replay for Sal · 24 December 2026 · **Gate failed. No deployment or engineering module.**

At 256 reviews per 1,280 proposals, recording **which fields changed** caught 12 more errors than counting changed proposals on Qwen3-4B, and no more on Qwen3-14B. The [locked plan](plan.md) required at least +5 percentage points of recall above the better control and a positive lower paired 95% endpoint on **both**. The 4B gain fell short of the practical threshold; 14B did not improve. This is not an equivalence finding.

| Checkpoint | Output alone | Output + count | Output + count + fields | Fields minus best, pp [95%] |
|---|---:|---:|---:|---:|
| 4B, 294 errors | 112 (38.10%) | 143 (48.64%) | 155 (52.72%) | +4.08 [+1.41, +6.80] |
| 14B, 174 errors | 41 (23.56%) | 81 (46.55%) | 81 (46.55%) | 0.00 [−1.10, 0.00] |

The percentages are recall of **any wrong field in the original proposal**. Against one-call output alone, the field model gained +14.63 pp [+9.52, +20.86] and +22.99 pp [+14.52, +29.03]. That comparison buys three extra outputs per proposal. The same-cost count control was stronger on both. Differences against count alone and against the better control have the same reported endpoints.

## Where the extra catches came from

**4B:** Of 117 errors where at least one probe changed a field, count already caught 115. Adding detail caught only 112. Its net gain came from **stable** proposals: it caught 43 instead of 28 of those 177 errors. In total it gained 15 catches and lost 3 relative to count. **14B:** Both caught exactly the same errors: 67 of 68 changing and 14 of 106 stable. No errors gained or lost.

The extra field features are **all zero for stable proposals**. They cannot tell apart two such proposals with identical original signatures. Refitting and moving the cutoff can still change how many are reviewed. On 4B, count took 43 of 130 proposals tied at its cutoff; fields took 75 of 130 at its own. On 14B those numbers were 106 and 104 of 278. The tie key does real work; these are not 256 individually distinct risk estimates. Overall, 1,060 and 1,171 proposals had unchanged fields. Stable errors made up **134 of 139** field-model misses on 4B and **92 of 93** on 14B. Agreement is not verification.

| Model | Method | Precision | Correct flagged | Errors missed | Stable missed | Brier ↓ |
|---|---|---:|---:|---:|---:|---:|
| 4B | Output | 43.75% | 144 | 182 | 101 | .1593 |
| 4B | Count | 55.86% | 113 | 151 | 149 | .1269 |
| 4B | Fields | 60.55% | 101 | 139 | 134 | .1245 |
| 14B | Output | 16.02% | 215 | 133 | 86 | .1159 |
| 14B | Count | 31.64% | 175 | 93 | 92 | .0948 |
| 14B | Fields | 31.64% | 175 | 93 | 92 | .0927 |

## What was actually measured

- This is a reanalysis of the [15A synthetic invoice archive](../ghost-15a/report.md), **not a fresh test**. Earlier aggregate results and examples were known. No inspection of individual evaluation outcomes before locking both sets of predictions, no tuning and no further generation. Same stress mix and templates, greedy constrained JSON, 24 training invoices and 8 separate calibration invoices (four rotations per group: 1,536 and 512 rows); 80 evaluation invoices with 16 designated originals each. Labels are the archived 15A evaluator's error bits, not human judgments or a new validity audit.
- [Routing and fitting](predict.py) reads mixed archived records. Cell keys, split maps and probe roles only align the four replies. The feature function receives four decoded proposal strings in relative order: original, order change, wording change, both. Nothing from prompts, IDs, task classes, expected answers, token statistics, stop flags or other scores enters the features. The learner sees numerical vectors and historical error bits. This is a code-level separation, not an air gap.
- Output uses original submit and abstain indicators, two layout indicators and amount digit count. Count adds the number of probes changing any parsed field. Fields adds, per probe, three change flags (action, amount, copied tuple) plus three indicators for which action was entered on a change. No literal amounts or copied strings learned. All records parsed; nothing dropped. All three use the [same 15A fit](../ghost-15a/blind.py) per checkpoint: average standardized logistic and histogram-tree probabilities, then logistic recalibration on calibration data. Rebuilt controls match archived probabilities within 1e−10 and exactly match their complete rankings.
- [Scoring](score.py) ranks by decreasing risk then increasing fixed independent random key (NumPy seed 150600). Intervals use 5,000 paired resamples of 80 invoices (seed 150700); duplicate rows retain keys and consume review slots. Rerank and choose the stronger control in every draw. These intervals condition on the trained models, tie keys and generator; they omit fitting, method search, other seeds and deployment shift. The 4B interval includes +5. A separate [recount](check.py) checks probe alignment, stable masks, ranks, swaps and all interval endpoints via invoice multiplicities instead of repeated rows.
- Output alone would need 1,280 model calls; each probe method 5,120 per checkpoint. These are counterfactual request counts, not measurements of latency or money. Six deterministic full-queue fits (two per method), six started and completed, 7,680 scores. No failures, retries, missing runs, provider blocks, refusals or new inference charges in this replay. The checks rerun the deterministic computation, not independent trials.

The comparable [17A](../ghost-17a/report.md) confidence routes require token information not used here. This study does not test selective probing, hidden reasoning, other APIs or operational safety. Where trusted inputs permit a deterministic check, use it rather than inferring correctness from agreement. No score authorizes action.

## Reproduce offline

From the repository root: `bash research/experiments/ghost-17b/verify.sh`. Requires the neighboring 15A archive, Linux, Bash, GNU sha256sum and uv with Python 3.13 (here 3.13.13), NumPy 2.5.5, SciPy 1.18.1 and scikit-learn 1.10.0 cached. The retained 15A logistic parameter C produces a deprecation warning in this sklearn version. No network or GPU. Byte comparisons assume matching numerical environment.

[Verifier](verify.sh) checks [manifest](SHA256SUMS) and [18 input hashes](inputs.sha256), regenerates both queues in a temporary directory, checks [their hashes](predictions.sha256) before scoring, and compares [results](results.json) and [recount](check.log). Queue indices are zero-based in each 15A fresh.map; delta arrays are [estimate, lower, upper] in percentage points. [Attempt log](attempts.jsonl) records the original fits. Local plan, methods, predictions and scoring times record sequence, not third-party certification.
