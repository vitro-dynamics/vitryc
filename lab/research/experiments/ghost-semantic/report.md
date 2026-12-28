# Two presentation probes before a proposed action — 24 Dec 2026
Private simulation for Sal. **The probes can help prioritize review. They do not certify a write.** On these tasks the simplest useful design scores the full input and two equivalent versions before considering a separate behavioral audit. Under a 20% review cap it caught almost as many original rule violations as 27 states. No equivalence claim. The most effective single probe differed by model.

## Test and outcome
240 fresh fictional dossiers (40 each in six previously used domain/templates), two instructions per dossier, each of two frozen checkpoints (Qwen3-4B and SmolLM3-3B). Each case has six sources, A/B options. Correct semantic action is determined from the top-ranked source for priority and distinct-source votes with explicitly specified tie fallback for majority. No judgment condition. Out of 480 original proposals per model, Qwen made 151 rule errors (71 priority and 80 vote), Smol 180 (94 and 86). 94/240 vote questions were ties, accounting for 59 and 50 vote errors. No live execution. With authoritative structured inputs like these, compute the rule directly rather than use an LM as the enforcement mechanism.

Protocol before inference in plan.md, code and replay in README.md. 33 observations per context = 25 original-plus-deletion audit states, two standalone presentation probes, and six controls/alternatives (joint change, unchanged repeat, four held-out presentations). 31,680 scored model inputs. Each model used the same 22 QR masks, followed by three sequential minimum-absolute-linear-margin acquisitions. Earlier work predicted LM behavior after deletion; here the **target is whether the proposed original action is wrong**. These cannot be compared as if measuring the same accuracy.

S swaps option meanings and inverts the displayed fallback letter, preserving the actual destination. R reverses source order, retaining all claims and the rank/majority policy. Always decode letters back to destinations before comparing. This is metamorphic testing, related to [Zheng et al., ICLR 2024](https://arxiv.org/abs/2309.03882); this study concerns selective review, not novelty of swapping. A change means at least one presentation was answered incorrectly, not necessarily the original. No change is not proof of correctness.

## Alarm without training: review any changed proposal
Each row is a separate rule, not a fixed review capacity. Entries are wrong originals caught / correct originals unnecessarily flagged.

|Alarm|Qwen|Smol|
|---|---:|---:|
|Unchanged prompt, different batching|1 / 1|1 / 2|
|S only|42 / 46|137 / 142|
|R only|62 / 37|33 / 38|
|Both transformations in one extra prompt|74 / 52|147 / 141|
|S and R separately, either changes|85 / 67|152 / 168|
|Require both to change|19 / 16|18 / 12|

Either-change reviews 152/480 (31.7%) and 320/480 (66.7%), catching 56.3% and 84.4% of wrong proposals. Error rates among apparently stable proposals: 66/328 (20.1%) and 28/160 (17.5%). On four withheld presentations (two different seeded source permutations, each with both label mappings), 111 and 171 original errors became correct at least once. Either-change caught 71/111 and 150/171 of those; 40 and 21 passed the two probes yet changed under a held-back presentation. 23 and 6 wrong originals stayed wrong on every tested alternative including the composition. The withheld proxy samples instability rather than proving presentation causality. Neither presentations nor masks are independent subjects.

## Fixed capacity: 96 reviews per model
Out-of-fold logistic ranking, separately by policy and model (8 folds of 30 dossiers; top 6 per fold and instruction, training only on other 210). The direct baseline sees proposal letter and absolute margin. Audit adds five features from the 25-state trajectory. Each probe adds its signed support for the original answer and a decoded disagreement indicator. No rule answer used as predictor. Except raw margin and the minimum-support heuristic, rankings require earlier labeled examples; they are not zero-shot. The capped rule is not the any-change alarm above.

|Information available|States incl. proposal|Qwen caught /151|Smol caught /180|
|---|---:|---:|---:|
|Small absolute original margin, no calibration|1|49|46|
|Calibrated original|1|47|55|
|Original + S|2|49|64|
|Original + R|2|60|52|
|Original + composition|2|55|72|
|Original + S and R separately|3|63|70|
|Minimum signed support, no calibration|3|56|68|
|25-state audit|25|62|55|
|Audit + S|26|64|70|
|Audit + R|26|66|60|
|Audit + composition|26|65|73|
|Audit + S and R separately|27|64|74|

Main paired differences in share of wrong originals caught, percentage points (95% percentile, 20,000 domain-stratified bootstrap draws of whole dossiers, conditional on fitted scores/ranks):

* 27 vs 25: Qwen +1.32 [−5.84,8.50], Smol +10.56 [2.70,18.60]. Not consistently positive across both.
* 27 vs 3: Qwen +0.66 [−6.08,7.33], Smol +2.22 [−2.63,7.06]. No clear added benefit from the 24 extra deletion evaluations on this target. This was not a noninferiority trial.
* Three states vs raw low margin: +9.27 [0.56,18.29] and +13.33 [4.81,21.97]. Against calibrated original with no probes, 16 and 15 extra errors. Secondary comparisons only. At 27 states 87/384 and 106/384 unreviewed proposals still wrong. With three: 88/384 and 110/384. Do not automatically authorize remaining cases.
* The highest-count single-probe alternative is checkpoint-dependent and selected after inspection. Counts do not by themselves establish a winner; e.g., directly testing two separate probes vs one composed yielded Qwen +8 [−0.71,11.83 pp] and Smol −2 [−7.43,5.17 pp], counts with intervals on recall differences.

## Cost and limits
Two extra full prompts can share the initial wave with QR22; sequential acquisition still needs three dependent waves. From 25 to 27 is +8% in state count, but +12.28% Qwen and +10.95% Smol in unpadded input tokens because most original audit states are shortened. Mean prompt tokens: 244.35 and 286.35; mean audit25 tokens 3980.54 and 5229.03. A direct three-state gate uses ~733 and ~859 tokens vs ~4469 and ~5802 for 27 (about 84% and 85% fewer). For *uncapped either-change only*, skip the second check if the first already alarms: R-first averages 1.79 extra evaluations Qwen, S-first 1.42 Smol, with serial latency and no fixed-budget ranking. Token counts are not timings or dollars. A model, task, template or tool change requires validation of semantic equivalence. Rank-preserving reorder is not safe for chronological or last-write-wins instructions; never replay a side effect. Use a parser and trusted policy check for actual authorization. Store original, mappings, controls and outcomes for inspection, not as a proof of integrity.

Checks in check.py reproduced all paths, verified semantic decoding and independent answers, and confirmed no changes in predictions after perturbing held-out labels and withholding diagnostic controls. Raw outputs: qwen.txt, smol.txt; check-*, cost-*, detail-* .txt. No claim of real-world harm prevention, freely generated tool-call performance, or reproducibility beyond this private synthetic comparison.