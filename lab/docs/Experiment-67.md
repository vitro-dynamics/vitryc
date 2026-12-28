# Experiment 67 · Refund reconciliation

## Protocol (frozen in `df8f0b0`, reference pool clarified after review)

Can a historical review distinguish a resent receipt from a second refund without clearing an incomplete case or accepting the wrong approval? Scope: at most one effect for one proposed order and amount, approved at execution. No effect is safe, not proof of fulfillment.

Cross seven synthetic ledgers (empty; matching at 99, 100, 199 or 200; wrong amount at 100; two matching at 100 and 199) with four decisions (approved as proposed, other order, other amount, denied; window [100,200)). Project each through complete, partial prefixes capped at 0/1/2, or timeout; show or hide the decision; deliver each visible row once or twice with stable IDs. Score all 560 projections equally, not as independent incidents. Also count distinct inputs.

**Reference-pool clarification.** The scored grid does not exhaust the possible histories. Before labeling visible inputs, add an eighth ledger listing two distinct matching effects in order `(199, 100)` and a fifth decision approving the proposed payment over `[90, 210)`. Cross all eight ledgers with all five decisions using the same masks. Combinations involving either addition are **unscored witnesses**: they inform labels but never add to the 560 scored projections.

Label each complete world before masking. For each scored projection, use the unanimous safety label across all worlds yielding identical visible evidence, otherwise `unknown`. A partial prefix showing only 199 can hide a second effect (4 projections). A hidden grant can cover 99 or 200 (24 projections each). Restricting the reference pool to the scored grid would incorrectly label the first four `clear` and the other 48 `violation`.

Compare `vitryc.core.verify` to a hand-built coverage-aware distinct-ID and approval rule on identical evidence. Isolate shortcuts by changing one rule at a time: count rows, assume returned history exhaustive, or check approval status alone (ignore binding and window).

Report wrong clears, wrong violations (including unsupported calls on ambiguous views), unknowns and avoidable unknowns. Separately probe false completeness, ID collision and contradictory copies. Reject the safety pitch for any unsupported core decision on the honest grid. Don't claim an advantage over competent rules unless fewer errors with no more unknowns. No customer records, frequency, labor or savings inference.

## Results

**For refund operations:** distinguish a retry from a second refund and flag an approval for another order, without treating a missing ledger page as proof. **No accuracy advantage over equivalent rules.** If those controls already exist, don't replace them on this evidence.

560 projections, 135 distinct inputs. The reference supported 20 clears and 170 violations, leaving 370 ambiguous. The implementation in `2f3a580` already included both witnesses; the protocol clarification does not change these results.

| Method | Wrong clears | Wrong violations | Unknown (avoidable) |
| --- | ---: | ---: | ---: |
| Vitryc | 0 | 0 | 370 (0) |
| Equivalent rules | 0 | 0 | 370 (0) |
| Count rows | 0 | 59 | 313 (0) |
| Assume complete, even on timeout | 266 | 0 | 104 (0) |
| Approval status only | 20 | 0 | 414 (44) |

These shortcuts isolate failure modes, not measured buyer practices. Of 59 bad flags, 57 asserted violations on ambiguous inputs and two contradicted known clears. All 266 bad coverage clears were unsupported, not necessarily actual errors in the hidden ledger. All 20 status-only bad clears contradicted known violations.

**Limits and stop rule:** both methods falsely cleared a hidden second effect when completeness was misstated or two refunds had identical IDs and payloads. Both deferred conflicting copies. Stop if the buyer cannot supply reliable scope, IDs and coverage. With equivalent rules, require independent evidence of lower investigation effort before pursuing a switching pitch. This tests normalized single-order safety only, not data acquisition, split refunds or prevention.

Replay: `python -c 'from vitryc.studies.value_refunds import run; print(run())'`.
