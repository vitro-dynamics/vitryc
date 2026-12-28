# 86 · What the decision checks establish

[Pre-run criteria](Assurance-86-plan.md) · [reproducible report and witnesses](../reports/assurance-86.json) · [gate](../vitryc/rules/gate.py)

**Finding.** In this four-node graph suite, no required omission produced a clear decision. In the separate integer policy suite, definitive decisions were sound on all tested inputs, but 676 partial inputs were deferred unnecessarily under the specified nonnegative-integer interpretation. The experiment did not change the evaluators or reinterpret stored history.

## Graph gate

The [reference](../tools/assurance/graphs.py) uses a per-ID maximum over visible versions and a forward topological fold of failed checks. It does not call the application's graph traversal, evidence selection or policy engine to compute the expected result. It compares that expectation with the actual pinned SDK gate. All nodes are necessary in the original graph. Conflict takes precedence. A genuine observed failure can still block a decision if a required path to it is present, even if a different branch is incomplete. An orphan failure cannot by itself convict the root. Only fully supported passes are clear.

Graph construction enumerates all 21 ways to give each non-root vertex at least one later consumer, with order A, B, C, D fixed. For each graph: 256 base vectors, each visible issuer changed in turn, each edge on a visible event independently dropped or relabeled as context. Separate clock and correction cases use inclusive cutoffs and two delivery orders. Not all combinations of faults or clocks were crossed. Counts are test inputs including repeats, not production frequencies.

| Family | Cases | Clear | Violation | Unknown |
| --- | ---: | ---: | ---: | ---: |
| Local states | 5,376 | 21 | 2,800 | 2,555 |
| Wrong issuer | 16,128 | 0 | 0 | 16,128 |
| Dropped edge | 16,320 | 0 | 9,268 | 7,052 |
| Context instead of dependency | 16,320 | 0 | 0 | 16,320 |
| Corrections and reversed order | 4,032 | 672 | 504 | 2,856 |
| Late parent | 252 | 0 | 63 | 189 |
| **Total** | **58,428** | **693** | **12,635** | **45,100** |

No mismatches of status or pass flag. Also saved, reopened and replayed one trace per verdict per graph (63 replays). Structural validation, actual source identity, concurrent scheduling and larger arbitrary graphs are not proved here.

## Integer order reference

[Checker](../tools/assurance/orders.py) · [existing evaluator limits](Policy-math.md). The new check reuses the earlier seeded syntax generator and independent complete-world interpreter. For each of 500 trees it samples one assignment of known values per field mask. Eight fixed controls include transitivity, impossible cycles, zero and adjacent integers above 2^53. All missing fields range over nonnegative integers, not floats or machine words. Only comparisons and Boolean operators occur.

**Why finite enumeration covers unbounded missing values for each selected input.** Keep every distinct observed value fixed. These anchors partition the remaining values into open gaps including the ranges below the first and above the last. If there are *m* unknown fields, take the smallest *m+1* nonnegative values in each gap, or all available values when the gap is shorter. For any assignment, replace its distinct values in each gap by the first representatives in the same order, keeping ties. Each comparison has identical truth, so by induction the whole formula does too. Every representative is itself legal. Thus the possible truth set is exact for these fixed inputs; we do not claim to have generated every input.

For request sufficiency, suppose two completions agree on all requested fields but disagree on truth. Switch the unrequested fields one at a time from the first completion to the second. At some adjacent pair truth flips. That pair uses at most *m+1* free distinct values per gap in total. Rank-compress the pair together, preserving agreement on all requested fields. The resulting witness would appear in the check. This requires independent unconstrained nonnegative integer domains; additional external constraints could invalidate the switching argument. When every unknown field is requested, agreement implies the same world automatically.

- 7,960 inputs; 502 complete; 323,808 representative evaluations including early stops when both truths had witnesses and all missing fields were requested.
- 897 exact clear, 790 exact violation, 5,597 exact unknown. No contradicted definitive decision or insufficient field request. Minimality of requests was not required.
- 360 missed clears and 316 missed violations. Example: `a < b AND b < c AND c <= a` is impossible, yet the engine defers without observed operands. Distinct predicates are not a general order solver. Test a future refinement separately before changing live semantics.

## Controls and reproduction

Run `python3 -B -m tools.assurance --report /tmp/assurance-86.json` from source, then compare to `reports/assurance-86.json`. Also included in `make audit-math`. No model, service or external solver is needed. The [runner](../tools/assurance/__main__.py) tests one altered source condition at a time in a temporary copy with a fresh interpreter. All 11 yielded a concrete discrepancy: missing node, missing fact, missing link, wrong issuer, oldest correction, ignored occurrence cutoff, ignored knowledge cutoff, late parent, orphan failure, comparison boundary and order complement. An infrastructure error does not count as detection. This is a targeted sensitivity check, not independent certification or a mutation score for untested code.
