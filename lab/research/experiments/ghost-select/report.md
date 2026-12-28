# Sal's offline Argus tests: selecting states and flagging uncertain reconstructions
24 Dec 2026. **Use trust states as observations with an ordinary linear fit, not as mandatory extra terms. Keep disagreement as an experimental way to choose a few next queries. Neither primary superiority criterion passed.** No calls to Qwen or GPU. The saved answer is a forced A/B action of one model, not ground truth about the world. The data were already used in choosing these questions, so this is an internal comparison, not replication.

## 1. What improved on 90.64%?
Exactly the same historical 1,165 unseen masks per instruction as ghost-qwen/sensitivity.txt. 48 dossiers, three instructions, 64 masks each. Of four trust-prefix probes (remove top 3,4,5,6), the top-five removal already belongs to QR22. The union costs 25 distinct observations. The original design's centered Walsh quadratic matrix condition number is 32.56 vs 3.50 for QR, compatible with but not proving the proposed mechanism.

|Method|States|Priority|Vote|Judgment|
|---|---:|---:|---:|---:|
|QR linear|22|90.64%|89.18%|89.53%|
|QR quadratic|22|87.90%|87.81%|89.96%|
|QR linear plus longest-prefix residual|25|90.90%|89.79%|89.70%|
|QR quadratic plus longest-prefix residual|25|88.33%|87.90%|90.21%|
|Joint linear plus 4 prefix indicators (primary H25)|25|90.64%|89.18%|89.96%|
|Plain linear fit to QR and trust states (L25)|25|**91.59%**|**90.56%**|**90.30%**|

H25 reduced Priority logit MAE from 6.930 to 6.744 but tied QR22's 109 errors. L25 made 98, 11 fewer (exploratory paired accuracy gain 0.94 pp [0.17,1.72]). Two different questions: where to measure vs what functions to fit. There are only two as-yet unseen masks per dossier on which the longest prefix residual can activate. H25 jointly estimates the slopes and indicators instead of limiting changes to those masks. The 39-mask pool untouched by either QR or the trust states gave 91.93/92.47/91.99% Priority for L22/L25/H25, consistent direction. No assumption that the extra states reduce continuous error: L25's historical Priority MAE was 6.991.

**Budget controls:** forcing all prefixes and the original state at the start of a 22-state QR design gave 91.74% vs 91.15% Priority with the same linear fit on 1,344 common unseen masks (+0.60 pp [−0.82,2.01]). With 25 states against QR22 plus 3 max-linear-leverage probes (1,728 shared unseen masks), Priority H25 scored 92.25%, L25 92.82%, geometric linear 92.53%. L25 vs geometric +0.29 pp [−0.35,0.98]. The trust-specific advantage is not established. The equal-count tests use different intersections; never compare one table's percentage with another's directly.

## 2. What does disagreement buy?
Predict where the QR22 linear shadow will disagree with Qwen. The 42 unobserved masks per dossier-instruction give 6,048 predictions and 613 errors. L,Q denote QR linear and quadratic fits. U is logistic error risk using log(1+|L|/s), log(1+|L−Q|/s) and opposite-sign indicator, s = observed-state logit SD per prompt. Eight folds of six whole dossiers each, no policy or mask from a held-out dossier enters that fold's calibration fit. This needs prior labels; margin alone does not. Same calibration with only the first feature picked exactly the raw margin flags. Compare high risk with small |L|, not with uncalibrated raw gap alone.

|Flags per prompt|Margin catches|Largest gap catches|U catches|U minus margin share of all errors, pp [95%]|
|---:|---:|---:|---:|---:|
|1|86|8|85|−0.16 [−2.03,1.81]|
|3|212|36|231|+3.10 [0.46,5.85]|
|8 primary|429|108|431|+0.33 [−2.36,3.10]|

8 of 42 = 19.05% flagged. 431/613 = 70.31% captured; 182/4896 = 3.72% error among unflagged vs 184/4896 = 3.76% margin-only. In the primary comparison U caught 53 errors margin missed and lost 51 it found. Primary criterion missed. Brier loss 0.07255 margin-only vs 0.06924 combined, lower is better; no claim of certified or generally calibrated uncertainty. Matched 12-dossier controls with the remaining 36 used for calibration: margin/U at eight flags 104/97 original, 118/107 reverse, 99/98 position-preserving. The same 25-state linear target with both Q and H disagreement features found 377/474 either way at 8 flags but 220 vs 185 at 3. Post hoc feature removal: 217 with Q only, 193 with H only at 3.

## 3. Adaptive use, exploratory
Starting with QR22 and measuring 3 extra states gives equal total 25. In a single batch of 3 then refitting linear, margin ended with 389 errors and U 373. In the post-run sequential version, choose one additional state, reveal its logit, refit both scores and rerank; reuse the same QR22-trained risk coefficients, no recalibration using the active outcomes. Of 6,048 original unknowns, count observed outcomes as resolved. Errors after 0/1/2/3 steps: margin 613/504/447/380; U 613/512/434/355. Final gain 0.41 percentage points [0.17,0.68] on the original 6,048 (conditional exploratory). On 5,616 still unqueried after three, accuracy 93.23% vs 93.68% (different unqueried masks). Static L25 leaves 474 errors. Controls at three have 99 vs 94, 130 vs 122, 104 vs 93 errors on 12 dossiers.

The value is finding bad predictions, not necessarily a better fit elsewhere. Sequential U queried 243 initially wrong states; refitting fixed another 31 and broke 16. Margin queried 224, fixed another 23, broke 14. Thus 19 of the 25 net gain came from which errors were queried. On just the 4,707 states unmeasured by every sequential and static 25-state comparator, U left 210 errors, margin 208 and L25 208. That intersection is selected by the competing policies, not a fresh unbiased test. Do not call these payment losses prevented.

## Checks and reproduction
plan.md and select_states.py frozen before scoring (freeze.sha256). Adaptive sequential, feature ablation, and extra paired intervals after results. 10,000 paired stratified bootstraps of dossiers; uncertainty conditional on fitted predictions, no multiple-testing adjustment. All methods use same evidence per comparison. verify.py independently fits the main regressions in 0/1 basis, hides unobserved scores including the held-out fold labels to check predictions do not change, and reconstructs the saved sequential choices. Same synthetic context limitations as ghost-qwen, no independent validation. For follow-up lock a budget and repeat on fresh dossiers, not a better selection of test masks here.

CPU only with Python 3.12, NumPy 2.5.5, SciPy 1.18.1, sklearn 1.10.0. Keep sibling ghost-qwen folder. Set PYTHONPATH=../ghost-qwen OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES='' and run in order via uv run --active --offline --no-project python: select_states.py, adaptive.py (writes selections.csv), verify.py. Saved stdout in results.txt, adaptive.txt, verification.txt. sklearn warns about future C deprecation; equivalent default regularization α=1. Related linear ablation surrogate: ContextCite arXiv:2409.00729; margin and committee sampling: ACL D08-1112. No claim these are exact replications.