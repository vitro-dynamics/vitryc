# Argus: six-group shadows after training — Sal's standalone synthetic check, 24 Dec 2026

**The task determined the interaction structure in this test.** Finite pairs beat Taylor quadratic on each of 15 trained tiny Transformers. When decisions followed a source-priority rule, higher orders mattered, particularly after removing the leading three sources. A rule-aware baseline beat the 22-state shadow there. No payment data, pretrained LLMs or real agents, no deployment or priority claim. Study of mathematical behavior only.

## Setup
plan.md and run.py hashed before training (freeze.sha256); analysis and checks written separately. Five initializations (4070–4074) shared across three tasks, two-layer Transformer encoder (16 features, two heads, GELU, pre-LayerNorm). 1,300 CPU AdamW steps × 96 fresh training examples per trained model; random patterns with uniform retained count. Six disjoint sources each have two scalar readings. An edit sets both values and a present bit to zero, retaining origin ID and slots. The groups do not overlap. A source's x_i is the mean of its readings. With a_i presence, v_i=a_i x_i, targets add .12 to either sum(v_i)/sqrt(3), half the sum of distinct unordered pair products, or the first present x_i in priority order (0 if none). Tasks explicitly span known degrees one, two and up to six. These are regression scores with positive vs nonpositive decisions. Training exposed the model to group deletions; only the specific records, not mask shapes, are fresh.

64 continuous held-out inputs shared across all seeds and tasks. Direct float64 scores on 64 masks for each of 20 checkpoints (81,920 scores). Training float32. Sign agreement with targets over all masks: sum 99.785%, pair 98.657%, priority 99.526%; minimum run 98.364%. Minimum R² by task .9999/.9976/.9995 rounded. No seed exclusions. Effects measured against the learned function, not against teacher labels. Masks from one example are not independent, and each of the five seeds sees the same evaluation inputs.

Taylor uses full-model derivatives through the same primitives at d=0 with gates a=1−d. Gradient plus half dᵀHd; equivalent to propagating the degree-two local polynomial, no remainder tested. Continuous interpolation of a binary gate matters for derivatives. Finite order two is the exact quadratic interpolant matching direct model evaluations of no edits, six single edits, 15 pairs. Equivalently f0 + sum(f_i−f0) + sum(f_ij−f_i−f_j+f0). These are real evaluations, not information extracted from one trajectory. Evaluated on the remaining 42 masks of size 3–6: 13,440 predictions per task including the matched random initialization reference. All states may be used for the separate decomposition, never as extra data for anchored prediction.

## Sign disagreements with the model on edited inputs
|task|unchanged|Taylor1|Taylor2|finite1|finite2|Taylor2 / finite2 MAE|
|---|---:|---:|---:|---:|---:|---:|
|init|753|55|45|9|3|.03032 / .00362|
|sum|4066|1306|655|79|63|.07179 / .00509|
|pair|5935|3262|2517|3631|225|.19733 / .01660|
|priority|4237|4044|4412|2435|1209|.39031 / .13107|

Under the priority rule even predicting no change beats local Taylor2. Finite pairs detect 3643/4237 true switches with 615 false alarms. Of examples where a 3-group deletion can switch the decision, two ranked attempts with finite pairs found 270/270, 263/263, 245/287 in the three trained tasks; Taylor2 found 270, 258, 183. Not evidence for net safety.

## Measuring order separately from extrapolation
Squared orthogonal Walsh coefficients on the uniform deletion cube, pooled across seeds and test examples after removing each example's constant. Order 3+ share is the fraction of within-example margin variance left by the best global degree-two least-squares fit using all 64 masks (diagnostic oracle, not the 22-point predictor). Raw anchored Möbius coefficients are not orthogonal. This is the classical low-degree pseudo-Boolean approximation problem; see [Hammer & Holzman](https://doi.org/10.1007/BF01541028), [Marichal & Mathonet](https://arxiv.org/abs/1001.3052), and adjacent [modality subset work](https://arxiv.org/abs/2612.29940). No claim to improve that theory.
|task|1st|2nd|3+|3+ across seeds|3+ teacher|
|---|---:|---:|---:|---:|---:|
|init|98.867%|1.018%|.115%|.005–.908%|—|
|sum|99.994%|.005%|.001%|.001–.002%|0|
|pair|67.200%|32.778%|.022%|.013–.027%|0|
|priority|67.254%|23.459%|9.286%|9.251–9.339%|9.425%|

Pairwise structure is not forced by learning; the task can introduce conditional effects. Even the exact priority teacher gives 8.743% finite-pair sign error here, versus 8.996% for learned models. Anchor placement matters too. Selecting 22 distributed points via pivoted QR instead of the near-original anchors reduced errors on the 29 commonly unseen masks for sum (.291% to .075%) and pair (1.907% to .528%), but raised priority errors (8.017% to 20.754%). No universal advantage.

## Post-run failure analysis
A priority rule is x1(1−d1) + d1 x2(1−d2) + d1 d2 x3(1−d3) + ... before bias. The third fallback needs the d1 d2 d3 term. Removing all first three groups causes 1165/2560 finite-pair errors (45.51%); keeping at least one of them leaves 44/10880 (0.40%). Example priority4070, input 0, remove groups 1,2,3,5 one-indexed: full −.46634, pair estimate −.62089, actual +.22273. A quadratic can see the move to group 3 but cannot observe a backup behind it at these anchors.

Exploratory non-neural prior: knowing the correct priority order, probe the seven successively longer leading deletions including no change. For any mask, copy the output with the same first surviving source. This would be exact for the teacher. On 38 masks per input unseen by either method the seven-state priority baseline made 60/12160 errors versus 622/12160 for finite pairs. It has extra structural knowledge, is not a general advantage of seven probes, and was identified after observing the failure. With known policy, check the simpler direct rule first. This result is not from the earlier 196 cases.

## Audit and rerun
Python 3.12, torch 2.10.0+cu128 CPU, numpy 2.5.5, scipy 1.18.1. From a fresh folder with scripts, uv environment with those packages and OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1, run `uv run --active --no-project python run.py sum` then repeat with pair and priority. Finally run analyze.py and check.py the same way. run.py creates checkpoint and exact output files, refuses existing .npz. results.txt includes seed counts, order shares, size slices, controls. checks.txt re-evaluates all 81,920 margins and signs in different batches from saved weights, and recomputes interpolation with explicit inclusion-exclusion and Taylor by summing Hessian entries. Small-step directional derivative discrepancies under 1.1e−7 first order and 3.9e−7 second-order coefficients. Internal checks only; not independent replication. No scale, compute or safety claim.