# Fresh Qwen confirmation: U versus margin at three probes
**Private, Sal, Dec 24 2026. Prespecified gate not met. Do not advance to the conditional second family.** The disagreement-augmented policy U had 35 fewer unresolved errors, but the lower bound was exactly zero. This is not proof of equivalence. The result does not establish reliable added value over just targeting close calls.

## Locked test
See plan.md, frozen.json, prereg.sha256 and README.md. Local precommitment before inference, not public registration. No model training. Frozen Qwen3-4B, forced A/B, 144 fresh fictional dossiers with disjoint seeds and unique names. Zero exact prompt overlap with the 48 development dossiers. Original topics: payments, shipping, meetings. Transfer topics: rail, repairs, events (new templates too). Three instructions (priority, vote, judgment) × 64 masks per dossier = 27,648 scores plus 3,024 repeat scores. All 144 retained. The 432 prompt tables share underlying evidence within dossier. Not three independent replications.

Frozen QR22 plus exactly 3 sequential probes. At each step fit L (linear Walsh terms) and Q (degree ≤2) by least squares on observed masks. Score by small absolute L, or U log odds −0.58230 −3.99936 log(1+|L|/s) −0.28102 log(1+|L−Q|/s) +1.33401 I[opposite signs]. s = observed SD. Full coefficients in frozen.json, fitted once on 6,048 original development predictions; the absolute gap alone is not rewarded here. U scores never recalibrated on confirmation data. No hidden scores in selection: score.py gives each policy a reveal callback for only its 22+3 observations. Compare final L sign with actual Qwen, not factual or authorization correctness.

## Primary result
|Unresolved sign errors out of initial 18,144 masks|0 extra|1 extra|2 extra|3 extra|
|---|---:|---:|---:|---:|
|Margin|1,860|1,636|1,428|1,241|
|U|1,860|1,618|1,408|1,206|

At step 3: 6.840% vs 6.647%, reduction 0.1929 percentage points, paired 95% bootstrap [0.0000, 0.3858] (0 to 70 errors). 58 dossiers favored U, 46 tied, 40 favored margin. 20,000 bootstrap draws of whole dossiers within domain, fixed seed 634115; no reseeding, threshold changes or extra dossiers. endpoint.py rebuilt the final regressions using 0/1 rather than ±1 features, then confirmed both sorted draws surrounding the lower percentile yielded zero: 468 negative, 68 zero, 19,464 positive. Preregistered condition was strictly positive lower endpoint. Not a rounding issue. The earlier 0.413-point difference was exploratory.

Each arm observes 1,296 additional outcomes. Among its own remaining 16,848 predictions, accuracy was 92.63% margin vs 92.84% U; the unobserved sets differ. Static 25 (QR plus three available trust-prefix additions, linear fit) left 1,547 errors. Both sequential policies were numerically better on this task. Do not attribute U's entire 654-error decrease from the 22-state start to disagreement: margin removes 619 too.

## Where the difference came from (secondary)
|Fresh domains|Margin|U|Margin − U|
|---|---:|---:|---:|
|Invoice routing|155|155|0|
|Shipping|237|242|−5|
|Meetings|217|213|4|
|Rail platform|215|194|21|
|Parts bin|220|211|9|
|Event entrance|197|191|6|

Original topic families combined: 609 vs 610 (−0.011 pp [−0.309,+0.276]). Transfer: 632 vs 596 (+0.397 pp [+0.143,+0.661]). New domains also changed wording and formatting, so not a domain-only effect. By instruction: priority 395 vs 395, vote 424 vs 407, judgment 422 vs 404. Descriptive, not rescue tests.

U directly queried 630 states whose initial predictions were wrong vs 600 for margin. Refitting corrected 94 other predictions and broke 70 for U (net 24), vs 70 and 51 (net 19) for margin. Thus 30 of 35 net fewer errors came from which states were resolved directly. On the 16,342 states left unobserved by both, errors 1,032 margin vs 1,033 U. This intersection is selected by the policies; it does not show a general advantage in reconstructing unseen states.

## Verification
Recomputed all choices via separate least-squares implementation (no deviations), confirmed final errors and endpoints. Identical prompts rebatched changed 18/3024 signs (0.60%); replacing those seven recorded margins per table and rerunning both policies left 1242 vs 1213. Rebatching is a sensitivity diagnostic, not evidence of a particular hardware cause. Model matched instructed rules on 82.32% priority and 82.22% vote; no answer key for judgment. Internal checks only. No release. See qwen-score.txt, qwen-verify.txt, endpoint.txt, qwen-paths.csv, and retained blocks in qwen/. No second-family logits requested or obtained.