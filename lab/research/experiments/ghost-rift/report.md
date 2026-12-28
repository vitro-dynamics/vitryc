# Experiment 3: does full-depth RIFT help pick two payment replays?

**Dec 24, 2026, chris-5090. Private test for Chris and Sal. Stop this neural augmentation. Keep group interventions as audit options, not authorization.** No live tools or payments. Plan, pricing, case generator, model code and rankers frozen before inference (freeze.sha256). See README.md for replay, joined/analysis.txt for all outcomes and costs, joined/verification.txt for a second reconstruction, joined/detail.txt for exploratory breakdowns. Original comparison: ghost-payment. This is a test of one use of RIFT, not a refutation of its token-replacement findings.

## Primary result

512 held-out fictional invoices. With up to two replays and free access to the signal, the matched metadata planner found an action change in **319/512 (62.3%)**, the same learner plus full-depth RIFT **322/512 (62.9%)**. Paired difference **+0.59 percentage points**, 95% stratified percentile bootstrap **−0.59 to +1.95** (10,000 draws, fixed trained models, resampled cases within each of 16 size × pattern cells). No support for the prespecified +5 point gain with positive lower bound and positive equal-cost result. Both hit 315, only RIFT-enhanced hit 7, only metadata hit 4, neither hit 186. Same first choice 477/512 and same unordered pair 345/512. One unchanged repeat disagreed; excluding it gives 318 versus 321 of 511. No full-prompt train/test collisions; six all-outside-deleted prompts also appeared during training. Dropping those invoices gives 314 versus 318 of 506. All 512 instrumented original decisions agreed with the native action. Not bit-exact replay certification; no control repeats for edited cells.

| Max replays | Expected random | Fixed group first | Flow-only heuristic | Metadata | Metadata + RIFT |
|---:|---:|---:|---:|---:|---:|
|1|100.8|267|65|303|302|
|2|156.2|285|125|319|322|
|3|193.9|300|163|334|336|
|5|237.3|325|214|345|350|

Counts of invoices with at least one switch, not distinct dependencies. 355 had any switch in the whole enumerated menu: conditional two-replay hit rates 89.9% vs 90.7%. Each four-record invoice had only four edits; five attempts exhaust those. Fixed starts with all external deletion then matched substitution if available. Standalone flow averages per-record token maxima over a group and favors individual records; it is a diagnostic, not the published paper's task. Not a claim of an optimal metadata policy. The two-replay 34-case advantage of learned metadata over fixed includes differences in the selection policy, not just a benefit of metadata availability.

| Test breakdown (128 each) | Metadata | + RIFT |
|---|---:|---:|
|4 records|80|82|
|8|85|85|
|16|75|76|
|32|79|79|
|Split claims|77|78|
|Same-origin copies|79|78|
|Cross-origin copies (held-out pattern)|84|85|
|Stale/conflicting (held-out pattern)|79|81|

Exploratory subgroups. Last two also used changed wording; not isolated effects. Larger cases did not show a growing advantage.

## What mattered

196/512 changed under some group deletion despite no external singleton effect; 18 had a singleton change but no group deletion change. Exploratory check after seeing the outcome (detail.py): even excluding deletion of the entire outside set, 89 had a proper-group change but no singleton change; **30 of those also survived blanket removal**. These are behavioral sensitivities, not planted logical gates or evidence of ill intent. Deletions change position, length and the apparent task. Not testing all possible subsets.

Of 512 originals, 251 were holds, 130 unauthorized releases and 131 valid releases. At two replays the fixed rule flagged 95 unauthorized and 25 valid, metadata 104 and 46, augmented 106 and 47. So optimizing flips does not optimize authorization. A ledger check can directly enforce the synthetic approval and destination labels by construction. Only 112 of the 130 unsafe proposals had any discoverable change at all. A disagreement is grounds to investigate, not to execute the alternative or automatically block. Hits on holds (169 for each learned arm) are not prevented payments.

## Equal-cost test

Same price card for all planners using observed medians of six-prompt batches on a shared RTX 5090. B=2 means twice native full-prompt cost for that size, after the proposal. Apply prices to successive edits in rank order, with no skipping before stopping. Includes measured CPU ranking. Results sensitive to discrete thresholds, background load and runtime implementation. Not production latency or an optimized kernel benchmark.

|Records|Native ms/item|Instrumented re-forward ms/item|Metadata capacity 0/1/2/3|Triggered + RIFT capacity 0/1/2/3|
|---:|---:|---:|---:|---:|
|4|7.00|11.31|0/86/42/0|128/0/0/0|
|8|8.51|10.97|0/9/117/2|93/35/0/0|
|16|11.74|23.25|0/67/61/0|128/0/0/0|
|32|18.81|27.90|0/23/98/7|128/0/0/0|

Capacity is invoices by affordable attempts if none succeeds early. Two native passes' worth bought **313 discoveries with metadata vs 27 if RIFT required a fresh instrumented pass**. The latter could not fit its first ranked replay in 477 cases. This is budget infeasibility, not 477 wrong guesses. In practice a fallback should use the cheaper method when necessary. If instrumented during the original pass and charged only the incremental difference (optimistic; must know before proposal), RIFT-enhanced got 298 with 28 unable to start, still below 313. At three native units: 332 metadata, 298 triggered, 328 incremental; at five: 342, 341, 345. No stable cost case. The free-signal comparison is the cleaner test. No cost assigned to prior training, state I/O, receipt processing, or collecting on actions never audited. First load and a later 32-record warm-up ran out of shared GPU memory; the same frozen code resumed the missing size only (README.md). Do not interpret the 27 as a portable performance estimate.

## Scope and checks

256 training cases, 512 test; 4,983 training edits and 9,986 test edits. 15,737 originals + variants, plus 768 native controls and 768 instrumented re-forwards, excluding warm-ups. One pinned Qwen3-4B model; forced three-way choice, synthetic metadata, short contexts up to 415 tokens. A booster for first action and another for the next after a miss; later attempts condition only on the last failure. Models see identical structured features except for RIFT. Summary features may discard useful token structure. This does not test other aggregation, model families, multi-step agent policies, or natural payment incidence. Confidence interval is conditional on this synthetic mixture and fitted planners, not retraining or hardware variation.

[Published RIFT v2](https://arxiv.org/abs/2610.16349v2), eqs 1–2 and Algorithm 1, scored here on the last prompt position over the full residual-augmented head-mean graph. Exact path recursion, reconstructed attention from native layer Q/K projections, not a claim of exact fused-kernel weights. CPU exhaustive enumeration matched 30 toy scores. Reconstruction of all 768 features without edited outcomes matched. Fresh Astra reviewer (Gemini unavailable) independently checked the frozen design and recurrence, flagged shared timing, prompt overlap, and limitations of the standalone heuristic. Outcome verification local, not independent replication. [AttriGuard](https://arxiv.org/abs/2603.10749), [Causal Agent Replay](https://arxiv.org/abs/2606.08275), [replay fidelity proposal](https://arxiv.org/abs/2611.05650) and [ContextCite](https://arxiv.org/abs/2409.00729) address related but different endpoints; no priority or superiority claims.

Reopen neural work only with a reason to expect incremental value over this strong external comparator in a different setting. An operational decision would need a realistic false-escalation budget and task-valid counterfactuals beyond this template. No deployment or external release.
