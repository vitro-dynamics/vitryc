# How precise is `vitryc.policy.evaluate`?

## Correlation-aware evaluation · 0.14.1

The standalone Python evaluator, CLI `evaluate` and HTTP `/evaluate` now reuse each unresolved comparison throughout the policy. The unchanged reference calculation below was rerun against the new engine; its acceptance check now also fails on **any** avoidable deferral or extra lookup.

| Same 709,344 cases | Observation-only | Correlation-aware |
| --- | ---: | ---: |
| Unsupported definitive answers | 0 | 0 |
| Avoidable unknowns | 55,416 | 0 |
| Correctly unresolved | 276,120 | 276,120 |
| Cases with unnecessary fields in `next` | 80,832 | 0 |
| Cases missing a needed field | 0 | 0 |

The rule `if(x, x, ¬x)` now clears because both consistent assignments pass. The **individual checks stay unknown**. A conclusion obtained this way adds `basis: predicate_logic` and `observed_status: unknown`; it is not an observation of x. A formula such as `if(x, y, y)` asks only for y. No model inference, assumed two-value field domain, or external solver is required.

For up to 16 distinct unresolved comparisons, a bit represents each possible joint assignment of comparison results. Equal comparisons share a variable, including reversed equality; inequality is its complement. Integer `a <= b` complements `b < a`. Other operators share a variable only for the same ordered operands and operator. A constant table gives a definite answer. For a mixed table compare pairs of rows differing only in one comparison: the operands of influential comparisons determine the missing fields still requested. All leaves, even in inactive branches, are validated first.

Each valid completion maps to a table row. Not every row necessarily maps back: different tests on the same field can have further semantic constraints. Thus this is exact on the grid, not a general theorem prover for integer ranges or transitive equality. Beyond 16 predicates, when operand types cannot be jointly satisfied, or during reconciliation with conflicting sources, keep the observation-only result rather than infer from a sample or an empty model. Legacy graph engines and finite planning intentionally use `evaluate_observed` to retain their original semantics. A policy that must **observe** approval must require that evidence explicitly; a tautology is never a receipt.

**Additional numeric check.** `python3 -B -m tools.check_policy_numeric` generates 500 seeded trees with 6–12 comparisons (`eq`, `ne`, `lt`, `le`). It selects one partial observation per mask of referenced fields and independently evaluates matching completions over 0, 1 and 2. Of 7,904 inputs, 1,784 were decisive, including 289 newly resolved. No sampled completion contradicted a decision, and no two completions agreeing on all requested fields disagreed on the outcome. This can catch counterexamples; it cannot certify all integers or minimality outside the Boolean grid.

## Original audit · 0.14.0

**No unsupported `clear` or `violation` in 709,344 cases.** The evaluator is conservative: it returned `unknown` in 55,416 cases where every completion agreed. All 233,568 complete inputs matched.

Run `python3 -m tools.check_policy_math` from the repository root. The [checker](../tools/check_policy_math.py) exits nonzero on an unsound verdict, a complete-input mismatch, a `next` omission or nonmissing request, or a grid-size mismatch. Results below are for [policy.py](../vitryc/rules/policy.py) at `a8fe8c9`.

| Total-world reference | Engine `clear` | Engine `violation` | Engine `unknown` |
| --- | ---: | ---: | ---: |
| All true | 188,904 | 0 | 27,708 |
| All false | 0 | 188,904 | 27,708 |
| Both possible | 0 | 0 | 276,120 |

`next` omitted a relevant field in **0** cases and requested a nonmissing field in **0**. It included at least one irrelevant missing field in **80,832** cases. That counts cases, not fields or actual lookups.

## Why the difference?

With `x` missing, `if(x, x, ¬x)` is true in both worlds: when `x` is true the first branch passes; otherwise the second passes. The evaluator sees two unknown branches and returns `unknown`. Likewise `all(x, ¬x)` always fails, but neither leaf has been observed. Even when `unknown` is exact, `next` can be broader than necessary: `if(x, y, y)` with both missing requests both, though only `y` changes the result.

The local rules explain why a definite result is safe under these assumptions. A definite leaf has both operands observed. For `all`, one definite failure suffices to fail and every child must pass to pass; `any` is the dual. A definite condition selects its branch, and an unknown condition yields a definite answer only when both branches agree definitively. Each step preserves a verdict valid in **every** compatible world, without assuming independent leaves. It does not preserve all correlations needed to find every such verdict. Treat `unknown` as a deferral, not proof that both answers are possible.

## Grid fixed before the run

- Generate every ordered tree with one or two gates: binary `all`, binary `any`, ternary `if` (condition, then, else). With two gates the inner gate occupies any one child position.
- Fill each leaf independently from `x`, `¬x`, `y`, `¬y`, `z`, `¬z`. Encode positive and negative literals as `eq` and `ne` against an observed `one = 1`. Every referenced variable is independently 0, 1 or absent. Do not count assignments to unused variables.
- For each partial observation, enumerate all total Boolean worlds consistent with it. A variable has **one value per world**, even across different branches or opposite literals. Evaluate each world with ordinary Boolean operations, not the engine. Unanimous true means `clear`, unanimous false means `violation`, otherwise `unknown`.
- A **definite verdict contradicted by even one completion** is unsound. An `unknown` despite unanimity is conservative. Count those separately, including the direction of each missed verdict. Require exact answers on complete evidence.
- A missing field matters if two compatible worlds differing only there give different answers. Fail on omissions from `next` or requests for nonmissing fields. Count extra missing fields separately: `next` need not be minimal.

There are 288 one-gate formulas. Expanding one of their 132 distinct gate/slot/other-leaf contexts with any one-gate formula gives another 132 × 288. Of 38,304 formulas, 1,008 use one variable, 16,704 use two and 20,592 use three. Weighting by 3, 9 and 27 gives **709,344 cases**. No sampling, deduplication by truth table or tuning.

This checks the nested evaluator on a bounded grammar. It does not test arbitrary arities or depths, other comparisons, invalid inputs, evidence quality or downstream planning. The correlations come from shared fields, not external constraints between distinct fields. These counts weight syntax and observations, not production frequencies.
