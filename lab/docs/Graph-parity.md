# 89 · Independent contract graph playback

[Standalone Node evaluator](../portable/graph.mjs) · [Differential runner](../tools/check_graph_parity.py) · [Saved counts](../reports/graph-89.json)

**58,510 snapshots agreed** on the decision, evidence state, selected versions and diagnostics listed below. That includes 709 clear, 12,654 violation and 45,147 unknown. These are deterministic test inputs, including repeats, not an estimate of production accuracy. No model, service or external verifier was called.

## Try a correction

From the project root, with Node 18+ and no npm dependencies:

```sh
node portable/graph.mjs < examples/graph89/cutover.jsonl
```

The [cutover example](../examples/graph89/cutover.jsonl) asks whether recorded evidence supported a migration at tick 4. Both a restore test and a caught-up replica are required. For a planned migration the policy checks aggregate shard size and the time window. For an emergency it checks an override instead.

Hold `at` fixed and change the final `known` in a copy of the input. The correction is **first** in the file, not last.

| known | Result | Why |
|---:|---|---|
| 4 | unknown | Cutover occurred at 4 but was not observed until 5. |
| 5 | clear | Replica version seen at 3 says lag 3, at the allowed limit. |
| 6 | violation | Corrected replica version seen at 6 says lag 4. |

This recomputes the answer from the supplied specification, events and clocks. It does not establish which contract is authorized, whether observations are authentic or complete, whether timestamps are accurate, or whether a migration actually took place. Select the contract and run independently. This is not a replacement for the pinned gate, journal checks or registry validation.

## Wire profile `vitryc-graph-v1`

One compact JSON object per line on stdin, at most 1 MiB per record. Use exactly the encoding returned by JavaScript `JSON.stringify` without indentation; the parser checks the round trip, rejecting duplicate keys and alternate number spellings. Use printable ASCII strings, nonempty without outer spaces. All numbers are integers from 0 through 9,007,199,254,740,991. No floating point, nulls or Boolean facts. The [example](../examples/graph89/cutover.jsonl) is a complete record.

- Input fields: `format` (the profile name), `spec`, `trace`, `at`, `known`. No expected verdict, preselected events or Python-computed rules travel to Node.
- `spec`: `description`, `target`, `policies` (1–32 names), `requirements` (1–256 IDs). Each requirement has `agent`, `policy`, `requires`. All required IDs must be declared; the target determines the closure. As for the built-in refund example, additional declared nodes can be outside this closure. Installing a custom Python registry separately requires a single connected target.
- `trace`: `run`, `model`, `events` (0–256 versions). Each event has `id`, `agent`, `policy`, `at`, `seen`, `facts`, and optional `requires` and `links` arrays defaulting to empty. Only `facts` and `seen` can vary across versions of one ID. Each `(id, seen)` is unique, `seen >= at`. Validate all versions even beyond the cut. Required edges are acyclic; no repeated, self or overlapping references. A named parent need not have arrived yet.
- Each policy has `known` constants and `rules`. No fact may overwrite a constant; facts and constants must be referenced. A comparison is `[label, operator, leftField, rightField]` with distinct fields. `eq`/`ne` compare like scalars, `lt`/`le` compare integers, `sum_le` sums an integer list with BigInt against a limit, `in` tests identifier membership, `subset` checks identifier lists as sets. Use a flat conjunction of comparisons or nested `all`, `any`, `if` groups (nonempty arrays, `if` takes condition/then/else; depth ≤12, ≤64 comparisons).
- Missing operands defer a comparison. False dominates `all`, true dominates `any`; an unknown condition can decide `if` only when its branches agree. Validate even inactive branches. This is historical observation-only evaluation, not predicate simplification or integer completion search.

Select the greatest `seen` for each ID among events satisfying both `event.at <= at` and `event.seen <= known`. Context never supplies a required link. A wrong agent or policy, undeclared dependency or required link recorded as context makes the decision unknown, even alongside a failure. Otherwise a failed local rule or parent occurring later than its child causes a violation only along an actual visible dependency path to the target. An orphan failure alone cannot convict. Missing support otherwise defers; only fully supported passes clear.

Output is one JSON line with `status`, `passed` (only true for clear), `evidence_state`, `missing`, `missing_links`, `conflicts`, `failed`, `pending` and `versions` (visible ID → selected `seen`, including context). Incomplete evidence and a linked violation can coexist. Exit 0 means evaluation succeeded, **not** that the gate passed. Bad input stops the stream with exit 2 and a diagnostic; earlier lines may already have produced results.

## Reproduce the comparison

```sh
python3 -B -m tools.check_graph_parity --check
```

Without `--check` the runner still checks every result and prints the report; `--check` additionally compares the saved file. It compares Node output with Python `contracts.claim` projections plus a pass flag derived from the expected status. It also checks Python status against the [four-node reference](../tools/assurance/graphs.py) or explicit scenario expectations.

- 58,428 inputs from [assurance 86](Assurance-86.md): all 21 ordered root-connected four-node shapes, including missing evidence, conflicting issuers, edge mutations, corrections, reversed delivery and late parents.
- 9 snapshots from `refund-graph.json`, `dispatch.json` and `graph-plan.json`. The planner fixture has no installed contract; the runner explicitly projects its requirements from the fixture, not from a live producer.
- 65 synthetic two-node cases across deployment review, test retries, logistics weight limits, migration lag and infrastructure permissions. Another 8 use the shared-ancestor cutover example, including the emergency branch and integer boundary cases.
- 18 separate invalid-wire controls must each fail without a verdict. These are Node rejection checks, not a claim of identical rejection behavior across languages.

This checks a bounded replay profile, not all graph outputs, storage, source adapters, policy approval, provenance, or an independently staffed audit. Agreement can miss shared mistakes in the interpretation of a rule.
