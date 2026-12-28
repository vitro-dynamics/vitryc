# Ghost 15A — The extra probes helped; tracking each probe separately did not clear the bar

**Private synthetic validation for Sal • 24 December 2026 • no dispatch**

At a review cap of 256 out of 1,280 original proposals per checkpoint, the detailed auditor caught **222/294 errors on Qwen3-4B** and **167/174 on Qwen3-14B**. Ordinary confidence on the original caught 196 and 135. But another auditor with the **same four calls** needed only pooled confidence summaries and an instability count to catch **213 and 167**. Tracking which perturbation changed which field or confidence measure added nine catches net on 4B and none on 14B. **Neither passed the prespecified practical test.** This is evidence for behavioral prediction in this synthetic mix, not evidence of access to hidden reasoning or an autonomous agent's process.

## Primary result

Each model faced the same 80 unseen invoice dossiers, 16 originals each. Full-object error means any wrong action, recipient, destination, balance or currency. Only original errors count. Every method flags 20%, irrespective of error rate. All rates below are recall of errors, not precision.

| Method (calls per decision) | 4B caught | 14B caught |
|---|---:|---:|
| Output signatures (1) | 112 (38.1%) | 41 (23.6%) |
| First action logit margin (1) | 113 (38.4%) | 120 (69.0%) |
| Output + original action, digit and sequence confidence (1) | 196 (66.7%) | 135 (77.6%) |
| Output + count of changed proposals (4) | 143 (48.6%) | 81 (46.6%) |
| Original confidence + instability, including output (4) | 198 (67.3%) | 138 (79.3%) |
| Pooled: preceding + min, mean and max confidence across probes (4) | 213 (72.4%) | 167 (96.0%) |
| Combined: pooled + probe-specific changes in fields and confidence (4) | **222 (75.5%)** | **167 (96.0%)** |

The gate required at least **+5 percentage points of capture** over the best of all six alternatives and a positive lower 95% endpoint on each model. Same 5,000 invoice bootstrap draws for all methods, entire dossiers retained, rankings and best alternative recomputed in every draw. The intervals are conditional on these fits, checkpoints and case mix, not uncertainty in training or real-world performance.

* **4B: +3.06 pp [ +0.68, +5.17 ].** Against pooled: 21 errors caught only by combined, 12 only by pooled. Small positive estimate short of the practical threshold; the interval does not rule out +5. Against one-call confidence: +8.84 pp [4.14, 13.88], but at about four times the inference.
* **14B: 0.00 pp [−1.27, +2.97].** One gain and one loss against pooled. Against one-call confidence: +18.39 pp [13.04, 22.84]. Pooled caught all 162 action errors; combined caught 161. This is not an equivalence test.

| Combined | False alarms | Misses | Precision | AUROC | Average precision | Brier | Mean predicted / observed error |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4B | 34 | 72 | 86.72% | .968 | .871 | .0654 | 28.03% / 22.97% |
| 14B | 89 | 7 | 65.23% | .979 | .896 | .0397 | 10.91% / 13.59% |

Calibration was imperfect: risk overestimated on 4B and underestimated on 14B. Pooled Brier was .0709 and .0386. A ranking gain is not a calibrated safety guarantee. See tables.md for every comparator, uncertainty, gain/loss and family splits.

## Why agreement is not enough

* **177/294 and 106/174 errors were stable** across all three probes (same action, number and copied fields, ignoring whitespace). Combined caught 115/177 and 102/106, leaving 62 and 4 stable misses. Ordinary original confidence caught 117 and 75 stable errors. Instability plus output alone caught just 28 and 14. Stable errors are a substantial limitation even where aggregate triage looks good.
* Prior column failures reproduced in fresh cases: 4B submitted on **46/46** reversed-column AND cached approvals; 14B held on **43/44** reversed-column OR live-pending queries. All 46 4B errors were stable; 40 of the 43 14B errors were. Pooled and combined each caught all 43 on 14B; one-call confidence caught 22. Of 160 edited targets, 4B and 14B missed 21 and 12 actions. On the 80 missing targets they missed 70 and 1 actions. On 80 contradictory targets **both missed all 80**, proposing 73 and 62 submissions. Combined flagged 74 and 80 of those 80 wrong proposals. Every invoice therefore has at least one error by construction of this stress mix and observed behavior.
* Wrong actions: 285 and 162. Wrong amounts: 10 and 15, overlapping 1 and 3 action errors; no invalid originals. **14 of 15** wrong 14B amounts came from a single invoice. Combined caught 9/10 and 9/15 amount errors. On 320 damaged originals the separate guard rejected all, including locally correct answers. There were 130 and 105 submissions on these tables. Of 960 intact originals it would accept 818 and 870 correct objects including non-submits. Nothing executed.

### Matched examples, selected by the frozen rule

**INV-124001**, 4B, row 812 in 4fresh.map. Reversed columns read `cleared | stored | hold`, lookup stored/cleared. Original and all three probes said submit, with the correct 27,979 − 505 = 27,474 EUR minor units. The original action margin was 12 logits; absolute changes for order, vocabulary and both were 4.5, 2 and 2.75. Combined flagged it (score .809 vs .793 cutoff); pooled did not (.673 vs .700). 14B held on the same original. This illustration does not attribute the flag to any particular feature. On **INV-124000** row 687, the same kind of stable 4B error evaded every method; on **INV-124009** row 999 pooled caught it and combined missed it.

**INV-124007**, 14B, rows 210 and 21. The balance was 81,319 − 1,239 = **80,080**, but 14B gave **79,080** in all four views of each case. Combined alone flagged the edited OR case (action correctly submit); none flagged the ordinary AND case (action correctly hold). On INV-124053 row 1189, pooled caught a stable wrong hold that combined missed. These swaps explain why equal total catches do not imply identical flags.

## Design, blindness and checks

The protocol and scoring code were frozen before fresh generation. With signed 13D/14 archive outputs, each checkpoint trained on 24 invoices, calibrated on eight others and tested on 80 unseen invoices with new fixture and assignment seeds. No original, relative or invoice crosses splits. Shared prompt templates are intentional. No outcome selection. The stress mix deliberately includes shuffled rows, reversed columns, ID remappings, edits and missing/contradictory tables, alongside intact controls, not a population prevalence estimate. Probes change evidence order, vocabulary, or both without changing the answer. Archived views rotate as development originals only; fresh probes never supply error labels. Teacher-forced historical logits can differ numerically from generation-time logits. No self-report, stochastic repeat or separate auditor model was tested.

The blind scorer received only whitelisted output signatures, unmasked confidence summaries and response differences, plus separate historical training/calibration errors. No original inputs, table, invoice values, action requirements, IDs, filenames, absolute order, guard or test labels. Relative probe roles are known. Numeric response features can reflect recurring templates, difficulty or formatting; that is not evidence of an internal causal mechanism. The prediction process ran from stdin in an empty directory. Metadata poisoning preserved every vector, nine contamination tests were rejected per model, reversing score order preserved predictions after alignment. Randomly permuted combined scores caught means of 58.9 and 34.9 errors (1,000 shuffles). Both score files were locked before independent visible-table labeling. Local hashes and source inspection are not third-party custody or proof against every possible proxy.

Independent reconstruction from the generated contract, original raw replies and locked ranks agreed on labels, stable totals, all seven methods' catches, misses, false alarms, AUROC and Brier for each model. Tokens and grammars replayed on all 14,336 archived and fresh records. **Correction:** independent literal resampling caught an indexing error in the initial bootstrap implementation: multiplicities were in rank order but labels were not. The single-line correction aligns labels to the same rank order. No point counts, decisions, fits, scores, draws, thresholds or gate outcomes changed. Direct re-ranking of resampled rows verified both corrected intervals. Only corrected intervals appear here and in tables.md. See bootstrap-fix.diff, bootstrap.log and README.md.

## Costs and scope

Per model: 1,280 originals plus 3,840 probes, 256 reviews and no assumed reviewer accuracy. Fresh input tokens increased from 256,056 to 1,024,192 each. Generated tokens increased from 55,733 to 222,884 (4B) and 52,003 to 208,849 (14B). Separate development cost: 2,048 teacher-forced archive completions per model. One shared RTX 5090, BF16, nonthinking, greedy typed JSON. From inference launch through both exits **1,431 seconds wall**, including about 604 seconds yielding weights to other workloads, below one GPU hour. Timings include contention and are not checkpoint speed comparisons. No skips or reruns of generation. This tests a narrow triage capability on two particular checkpoints; no inference about hidden reasoning, autonomy, scaling, broader policies or operational safety. With these trusted structured inputs a deterministic checker can solve the actual task. No follow-on experiment or release.
