# Exact integer-order decisions · v1

For a policy involving **only** nonnegative integer comparisons, `evaluate_order` asks what the formula would say in every possible completion of the missing values. This is **not** evidence that a missing event happened. Existing graph gates, recorded history and planners do not call this profile automatically. No previous decision is silently upgraded.

```python
from vitryc import evaluate_order
rules = [["above", "lt", "a", "b"], ["below", "lt", "b", "c"]]
print(evaluate_order(rules, {"a": 8, "c": 9}))  # violation: no integer in this gap
print(evaluate_order(rules, {"a": 8, "c": 10})) # unknown: b=9 passes, b=8 fails
```

```sh
printf '%s\n' '{"rules":[["above","lt","a","b"],["below","lt","b","c"]],"evidence":{"a":8,"c":9}}' | vitryc evaluate-order -
```

This is a diagnostic: read the returned status, not the process success code. `clear` means all completions pass, `violation` means none do, `unknown` means there are concrete examples of both. `witnesses` contains hypothetical values for missing fields, **never observed facts**. `observed_status` is the original observation-only answer. When ambiguous, `next` requests all missing fields, not a guaranteed minimal subset. Use ordinary evidence checks if the source's presence is itself mandatory.

## Scope and argument

At most six distinct operands, 64 comparisons, depth 12. Observed values are nonnegative integers of at most 256 bits. Missing values range over **all** nonnegative integers, not just observed values, machine words or a finite cutoff. Predicates `eq`, `ne`, `lt`, `le`; flat conjunction or `all`, `any`, `if` (condition, then, else). No strings as values, floats, Booleans, negatives, arrays as evidence values, sums or unmodeled constraints. Select this profile only if those assumptions hold. Unsupported requests fail. No approximation fallback.

The [Python implementation](../vitryc/rules/orders.py) starts with the ordered equivalence classes of equal observed values. Each missing field can tie an existing class or occupy a new slot before, between or after classes. Removing the last inserted field from any final ordering gives its predecessor, so insertion covers every weak order compatible with the known values. For each order, assign the least possible value to each free class starting at zero, strictly increasing across classes. If a fixed value falls below that minimum, no realization exists; otherwise this constructs a valid one. Every supported comparison depends only on this order and tie structure. By structural induction so do `all`, `any` and `if`. An observed pair of different verdicts suffices to stop early. At six free fields there are at most 4,683 ordered partitions. The argument is specific to this grammar, not a formal machine-checked proof of all implementation behavior.

## Standalone Node comparison

[Node implementation](../portable/orders.mjs) uses `BigInt` and Cartesian products over finite representatives instead of enumerating ordered partitions. It imports no Vitryc code. Each gap between adjacent known numbers, including the initial and final rays, needs at most `m` distinct free ranks for `m` missing variables. Replace the used values by the first available ranks while preserving order and ties. Every resulting assignment is a legal completion and every original assignment has an equivalent representative. Thus both implementations should return exactly the same possible verdicts under the stated assumptions.

Input: one compact UTF-8 JSON line `[rules,[[name,"decimal"],...]]` in Node `JSON.stringify` form (no whitespace or duplicate keys); use **decimal strings** for the anchors to avoid JavaScript number rounding. A plain status is printed per record. Nonzero exit invalidates the comparison; do not trust partial output.

```sh
printf '%s\n' '[[["above","lt","a","b"],["below","lt","b","c"]],[["a","8"],["c","9"]]]' | node portable/orders.mjs
python3 -B -m tools.check_orders
```

[Results](../reports/orders-88.json): v86 exhaustive representatives agreed on all 7,960 selected inputs, including 360 newly clear and 316 newly violating. No wrong definitive answers or insufficient next requests. Python and Node agreed on those plus 182 additional inputs (180 five/six-field cases and two boundary controls). The complete-world interpreter checked 13,870 witness assignments. Four malformed wire controls were rejected. No claim of full graph-engine verification, independent organizational review or equivalence for arbitrary invalid syntax.
