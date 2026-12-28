# Vitryc by Vitro Dynamics Limited · What improved after routing?

**Use the structured checks when the required evidence exists. Keep the model in review mode.** The strongest repeatable improvement was to move five precisely specified tasks out of language-model inference and into closed checks. This is a change to the verification system, not a new model or a correction to base weights.

## 115–116 · Check content separately from scope

[Plan](Review-115-plan.md) · [scores](../reports/review-115/summary.json) · `69f6a55`. Qwen3-4B, CPU BF16, 12 synthetic domains, 96 eligible final claims (one correct and one incorrect claim per subject) in both orders. The previous report-scope contract blocked the mismatched twins. The old study 114 prompts carried both the scope test and the claim. The new prompt asks a binary question only after scope has passed. This changes several things at once, including wording and labels. It is unsuitable for unresolved or incomplete evidence.

| Correct /96 | Native old | Old bias | Old trained | New single | New paired | False supports, trained → paired | Newly wrong vs trained |
|---|---:|---:|---:|---:|---:|---:|---:|
| Evidence first | 50 | 60 | 67 | 75 | 76 | 29 → 7 | 13 |
| Claim first | 48 | 54 | 50 | 69 | 70 | 43 → 2 | 21 |

The paired score averages the normal margin with the sign-corrected reversed-label margin. Two passes gained just one right answer per order over the new single pass. Neither order met 80%. Requiring all four answers to agree left only 25 decisions, 9 of them wrong. Do not equate agreement with correctness.

The early forecast uses three intermediate projections (after 9, 18 and 27 of 36 layers) before final inference. AUROC was .790 vs .874 for final uncertainty. On the later study 118 cases the same ranking scored .791 vs .859. Neither passed the ≥.80 and better-than-final gate. The earlier score is a ranking, not a probability; no early exits or claimed latency savings.

## 117 · Require evidence from both sources

[Plan](Agreement-117-plan.md) · [results](../reports/agreement-117/summary.json) · `88ae280`. A synthetic primary and archive were compared in both orders including disagreements on identifiers, content, lifecycle and missing inputs. 1,440 deterministic comparisons (48 subjects × 15 conditions × 2 orders), not 1,440 independent documents. The new adapter returned the agreed text on all 96 clean inputs, withheld on 960 violations and 384 unknowns, and wrongly admitted none. A deliberately weak caller accepting the primary's self-declared status admitted 720 of the 1,344 unsuitable comparisons. This is an integration control, not an estimate of customer error rates. Exact matching can reject equivalent wording; identical mistakes, forged provenance or two copies of one source are not detected. Use separate authenticated channels and independent request metadata. See [custom rules](Use-cases.md#compare-two-actual-reports).

## 118–119 · Apply five specialized checks, then prioritize review

[Plan](Hybrid-118-plan.md) · [results by domain](../reports/hybrid-118/summary.json) · `0291e2e`. The five tasks were selected after 115. We froze narrowly specified parsers for invoice totals, build thresholds, tool choice, first workflow step and permit validity. The new panel used 96 claims in the same 12 task families, including 48 with alternate wording. Each order reused the same claims. The exact grammars and parsers were co-designed; this is not a claim of general natural-language understanding.

| Method | Correct /96 | False support | False rejection | Review |
|---|---:|---:|---:|---:|
| Model only, evidence first, paired | 73 | 7 | 16 | 0 |
| Rules + paired, evidence first | 92 | 1 | 3 | 0 |
| Model only, claim first, paired | 72 | 3 | 21 | 0 |
| Rules + paired, claim first | 92 | 0 | 4 | 0 |
| Rules + **one** evidence-first pass | 92 | 1 | 3 | 0 |
| Rules + both normal orders, disagreement to review | 89 | 0 | 0 | 7 |
| Rules + one pass, lowest 14 model margins to review | 82 | 0 | 0 | 14 |

Both paired hybrid arms passed the predeclared improvement criteria. Each got 45/48 original and 47/48 alternate statements right. They corrected 19 and 20 decisions respectively without breaking a previously correct paired answer. The two arms made different errors. Each specialist was right on 8/8. A single normalized evidence-first pass on 56 remaining claims tied the paired total. In deployment terms this would require 56 instead of 96 model calls, but the comparison actually measured every arm. The 14 lowest-margin items contained all four residual errors and ten correct answers. This is a **post-inference queue**, not an early warning. The budget and disagreement policies were separate; no abstention counts as success.

## 120 · Harder replication, agreement fails

[Plan](Hard-120-plan.md) · [observations](../reports/hard-120/summary.json) · `28442a1`. 197 requests: 96 conflicting records withheld before tokenization, 5 unsupported forms sent to review, 40 specialist checks and 56 eligible model cases. The last seven model tasks had new wording, similar IDs, swaps and obsolete values. Each valid claim used two orders for the comparison; the model never saw a disputed report.

- Single evidence first: **92/96** correct (52/56 model-only), four false rejections, no false supports. Single claim first: **83/96** (43/56 model-only), thirteen false rejections.
- Requiring order agreement: **83 correct, 4 wrong, 9 to review**. Coverage 87/96 (90.6%) or 87/101 (86.1%) including unsupported inputs. Correctness among decisions 83/87, not 100%. The extra pass withheld nine correct evidence-first decisions and caught none of the four wrong ones. The clean replication gate failed.
- All four shared errors were true claims about the holder of a badge after a swap. They remain errors here, even though a later structured ledger could handle the operation. The current evidence favors evidence-first for shadow evaluation, **not** autonomous approvals. No budget-queue replication was specified here.

## 121 · Use structured custody events when available

[Plan](Transfers-121-plan.md) · [replay](../reports/transfers-121/summary.json) · `a6f3d47`. Twenty-four fresh ledgers, two claims each. Expected answers follow the query back to the starting holder. The implementation independently replays swaps forward through an operator-supplied cutoff. Model vs ledger, 12 claims per depth: zero swaps 12 vs 12, one 6 vs 12, two 6 vs 12, three 5 vs 12. **29/48 vs 48/48.** All 120 negative controls withheld (five constructed faults per ledger). The model got a rendered description, the program got structured facts; this is an interface comparison. The program does not extract events from prose, authenticate them or detect upstream omissions hidden by renumbering.

## Reproduce

Run `make audit-domains` from the source tree to replay the saved logs, contracts and metrics without weights. Plans, digests and forecasts establish recorded consistency, not third-party execution attestation. Qwen3-4B is pinned locally. 624 + 384 + 112 + 48 = **1,168** planned, started and finished inference decisions; 98,824 input tokens, 418.41 summed timed batch seconds, no errors, missing outcomes, retries, GPU use or hosted fees. These counts include repeated measurements, not independent business events. No base weights changed and no public release was made. The [Core examples](../examples/review_pipeline.py) and [Neural Lab helpers](../neural_lab/README.md) are separate. The latter do not include the studies, model weights or Core gate. Next test: independently authored task formats and source exports; keep these panels as regression checks, not fresh evidence.
