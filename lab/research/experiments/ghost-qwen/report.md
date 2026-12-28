# Can a six-group shadow predict frozen Qwen? — December 24, 2026
Private synthetic study requested by Sal; no training, real invoices, customer data or external actions. **Yes for concentration of score variation; no clear win for the proposed trust-chain predictor.** On the explicit priority instruction, four ordered states helped compared with pairs alone but did not clearly outperform four shuffled states. On a common holdout a simple linear predictor with 22 spread-out observations beat the 26-state hybrid in each policy. That last direct comparison was exploratory.

## Protocol
48 fictional dossiers (16 each for payment routing, shipping and meeting rooms). Each has six independent origin identifiers, two per tier with an explicit total rank. Claims can agree, conflict, or mention a duplicate. Each origin's whole bundle is one group; no test of alternative overlapping partitions. Three natural-language instructions per dossier with identical records: use the highest-ranked available source, majority vote among sources, or weigh credibility. Randomized source ordering and fallback. All 64 masks, logit margin A−B of first-token choice restricted to A or B in frozen Qwen3-4B, nonthinking, no fine-tuning: 9,216 primary evaluations. Two 12-dossier order/position controls add 4,608. Rebatch checks add 1,008; 14,832 scored executions. No cost or latency analysis. Protocol and prompts frozen (plan.md, freeze.sha256); estimator details in README.md. Raw logits in blocks/. Confidence calculations cluster by the 48 dossiers, stratified by domain, not by correlated masks. No independent replication. The generated texts are templates, not a corpus of real correspondence.

## Capacity: what can be explained with the benefit of all 64 answers?
|Instruction|Order 1|Order 2|3+|Median dossier 3+|Left after adding four priority terms|Left after four shuffled terms|
|---|---:|---:|---:|---:|---:|---:|
|Priority|78.80%|12.76%|8.44%|8.24%|6.03%|6.88%|
|Vote|78.61%|12.57%|8.82%|8.67%|6.83%|7.29%|
|Judgment|79.23%|13.61%|7.17%|7.18%|4.95%|5.67%|

Uniform Boolean Walsh decomposition; sum squared coefficients over dossiers after dropping each constant. 90% criterion passed on all three. Last two columns are residual squared error / within-dossier sum of squares after **oracle** least-squares fitting quadratic plus four prefix indicators to all outcomes. This does not measure prediction accuracy, truth, or the output of a 26-state interpolation. In particular the full oracle quadratic makes 112, 109 and 129 sign errors in 3,072 responses per policy, largely because it knows every mask when fitting. The real 22-state estimator has fewer data and extrapolates.

## Prediction: using only the original, all single deletions, and all pairs
Per policy: 2,016 unseen masks deleting 3–6 groups, including the empty-evidence case. Loss = disagreement with Qwen's forced binary choice. An incorrect model answer is still the target.

|Instruction|No-change errors|Singleton errors|Pair errors|Pair accuracy|Actual switches found|False alarms|
|---|---:|---:|---:|---:|---:|---:|
|Priority|653|440|312|84.52%|446/653|105|
|Vote|636|401|333|83.48%|414/636|111|
|Judgment|660|425|350|82.64%|435/660|125|

For priority, pair accuracy goes from 91.15% at three removals to 81.53%, 75.35%, 52.08% at four, five and six. Across all 42 unseen masks, errors with some top-three origin present are 202/1632 (12.38%) vs 110/384 (28.65%) with all three missing. Compare to 0.40% vs 45.51% on the deliberately trained fallback task. Qwen follows the stated priority rule on 82.88% of all masks and majority on 89.55%. It is not a pure priority circuit. No correct-answer label for judgment.

## Does H help beyond buying more observations?
Define P2 by anchored inclusion-exclusion. Add the four measurements after deleting the top 3,4,5,6 ranked origins successively. On a mask containing a leading deleted chain of length k≥3 add the residual y(prefix k)−P2(prefix k) to P2 of the requested mask, choosing the longest such chain. Same construction for an independently shuffled order. Unseen = neither method observed it. Same 1,697 per policy. H can change P2 on just 170 of these; four unseen masks per dossier before excluding shuffled probes.

|Instruction|P2 errors|H errors|Shuffled H errors|Pure prefix lookup errors|H reduction vs P2, pp [paired 95%]|H reduction vs shuffle, pp [paired 95%]|
|---|---:|---:|---:|---:|---:|---:|
|Priority|244|230|237|341|0.825 [0.117,1.591]|0.412 [−0.470,1.296]|
|Vote|255|231|256|420|1.414 [0.650,2.237]|1.473 [0.648,2.352]|
|Judgment|258|236|253|357|1.296 [0.414,2.281]|1.002 [0.000,2.064]|

On priority H reduced margin MAE from 9.019 to 8.561 (shuffle 8.896). On the 170 eligible-to-change rows H cut 52 errors to 38. Raw gains vs pairs were directionally consistent in 12-dossier controls, but the predeclared test required a positive lower bound vs both rivals on priority, so **not passed**. Stronger results for vote, which explicitly told Qwen to ignore rank, make a hierarchy interpretation less certain. Rank is confounded with source type; a useful predictor of behavior would not prove reliance on the instruction. Exploratory averaging over all 684 other orders with different leading-three sets gave +0.395 pp [−0.293,1.122] priority, still inconclusive.

## A simpler challenger
Select 22 observations by pivoted QR using only the candidate quadratic design (no outcomes); fit a linear least-squares model or a quadratic interpolant. On the planned 1,392 common unseen masks per policy for the two 22-point designs the linear model had 147/159/172 errors vs anchored pairs 204/235/237. After seeing those results we also restricted all methods, including both H chains, to the same 1,165 unobserved masks per policy:

|Instruction|Anchored pairs (22)|H (26)|Shuffled H (26)|Spread quadratic (22)|Spread linear (22)|
|---|---:|---:|---:|---:|---:|
|Priority|13.39%|13.22%|13.22%|12.10%|9.36%|
|Vote|15.11%|14.16%|15.36%|12.19%|10.82%|
|Judgment|14.68%|13.73%|14.51%|10.04%|10.47%|

This comparison does not put a second-order architecture above a simpler one. Sampling and fitting both change, so their contributions are not separately identified by the linear vs H contrast. The spread linear model is an ablation surrogate in the spirit of [ContextCite](https://arxiv.org/abs/2409.00729), not its exact sparse fitting method. Compare [RAG source attribution](https://arxiv.org/abs/2507.04480) and [low-degree Boolean approximation](https://arxiv.org/abs/1001.3052). No priority claim. Do not infer safety, hierarchy understanding, correctness or applicability to other LLMs.

## Checks
Changing batch composition on identical prompts changed 6/1,008 signs. Reversing display order changed 338/2,304 signs; preserving positions while hiding rows instead of deleting changed 95/2,304. In priority alone those rates were 120/768 and 38/768. No causal claim separating evidence dependence from presentation. Phase 1 GPU load hit memory contention; successful unchanged retry, no missing blocks. A second implementation (verify.py) solved Boolean monomial interpolation systems instead of Walsh/prefix code and reproduced primary sign counts and least-squares residuals. All 2,304 hide conditions retained exactly the token sequence of the deleted version apart from index gaps. Full logs in results.txt and checks.txt; post-run diagnostics in sensitivity.txt. Follow README.md for rerun instructions.