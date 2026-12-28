# Ghost 17B — does it matter which field changed?

Private, 24 Dec 2026. Single offline retrospective replay, not confirmation. The
15A and 17A reports (including aggregate results and their published examples)
are known. No examination of individual evaluation outcomes, new generation,
feature/fit search, or changes to 15A. Freeze this plan then the methods; lock
both checkpoints' predictions before opening either fresh.Y. Local hashes and
clock records document intended sequence, not external custody.

**Target.** Review 256/1,280 original proposals per checkpoint for any wrong
field (15A error flag), never replace or execute one. Same Qwen3-4B and 14B,
scored separately. Preserve 15A maps: 24 training and 8 calibration invoices
(1,536 / 512 rows, all four orientations per group) and 80 evaluation invoices
(16 originals each). Align within group by XOR relative role (original, order,
vocabulary, both). Routing keys for joining and clustering only. Pass only
decoded proposal.text strings to feature extraction; no prompt, truth, IDs,
model telemetry, stop flags or task metadata. Fail closed on incomplete data.
Use development error bits only for fitting.

**Matched fits.** Rebuild 15A's output (O: submit, abstain, newline, colon-space,
amount digit count), instability (O + number of probes differing on any field)
and one extension: instability + per relative probe action, amount, copied
tuple change bits and transitions into submit, hold or abstain (only if action
changed). Compare parsed fields, ignoring layout; never learn literal numbers
or copied values. No extra information on stable rows, by construction. A
change into abstention need not signal the same risk as a numeric disagreement.
Use 15A blind.py's standardized logistic + histogram tree average and logistic
recalibration unchanged across all three. Compare reconstructed controls with
locked 15A scores/ranks before accepting the replay. Use original independent
ties (NumPy default_rng 150600 in map order, smaller first). Calls implied:
one, four, four. No fitted-model selection.

**Gate.** Require the extension to gain >=5 percentage points in error recall
over the stronger of the two controls and have strictly positive lower paired
95% percentile endpoint on BOTH checkpoints. 5,000 paired invoice resamples,
default_rng 150700 reset per model, sorted invoice order. Rerank all copies
(inheriting ties) to 256 and reselect the stronger comparator per draw; no
refitting. Missing scores, fewer than 40 errors or empty denominator invalidate
success. Report individual differences, swaps, false alarms, misses, precision,
Brier and stable vs changing coverage descriptively. Stable = identical fields
in all four. No exploratory evaluation slices or tuning. If either fails,
stop with evidence only; if both pass, offline demonstration and regression
check only. No API, dispatch, live integration or deployment.
