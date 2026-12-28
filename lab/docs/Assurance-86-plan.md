# Vitryc 86 · acceptance protocol before execution

Baseline `b12d9c1`. Do not change the evaluator to improve the score. Separate two questions: does a graph gate ever decide without support, and does a standalone integer policy ever contradict a compatible completion? No private data, model, external service or actions.

## 1. Pinned gate

Enumerate **all 21** root-connected graphs over four nodes ordered A, B, C, D (root D; a dependency points to a strictly earlier letter). Each of A/B/C must be named by a later node at least once: 7 × 3 × 1 choices. For each graph enumerate all 4⁴ vectors of absent, missing local input, pass, fail. Compare the actual SDK gate with a separately implemented path reference. On complete delivery of each vector, independently drop each observable dependency in turn, also test each as a context-only link. Vary the asserted source identity. Add a clock suite covering occurrence and observation cutoffs, future corrections, ties at the cutoffs, a parent later than its child, and reversed delivery. Include local failure on an orphan record, shared ancestors and contradictory evidence. Count separately by expected state and graph family. Report case counts, not estimated field accuracy.

Expected semantics: conflicts in required evidence preclude a definitive label. A linked, observed failed check or a prerequisite later than its visible dependent blocks the claim. A failure reachable only via an unobserved link is not sufficient to accuse. Clear requires every required node, asserted link and passing check. Otherwise defer. The `passed` flag is true exactly for clear. Fail on **any** mismatch. Keep missing inputs distinct from malformed input. Check stored replay separately from direct gate evaluation on a subset.

## 2. Unbounded integer comparisons

Test `eq`, `ne`, `lt`, `le` and nested `all`, `any`, `if` over nonnegative integer fields. Use an independent order-based reference, not the evaluator's predicate table. Include transitivity, equality, adjacent anchors, zero and anchors larger than 2^53. Generate 500 trees of 6–12 comparisons over four fields with seed 834, all partial masks, deterministic anchor selection. For each fixed partial assignment, the reference must cover all possible orderings in the unbounded missing domain, not merely the values 0–2. A complete assignment must be exact. Any contradicted clear/violation, nonmissing request or pair of completions agreeing on `next` but disagreeing on truth fails. Count conservative unknowns separately and retain concrete examples. Do not infer from empty sets. No claim about arrays, strings or unconstrained mixed types.

## 3. Negative controls

In disposable copies of the actual implementation weaken checks individually: required dependency, missing observation, source mismatch, correction selection, occurrence or knowledge cutoff, parent order, and comparison boundary or complement. Each must be detected by a reference disagreement. Require one unmodified passing baseline, one edit per mutant, and a concrete witness. Import failures, exceptions, syntax errors, no-op edits and timeouts do not count as detections. Keep the live working tree untouched. Report survivors, scope and exclusions. This is a check of these controls, not mutation coverage of the whole codebase.
