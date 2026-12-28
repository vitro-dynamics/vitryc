# Can the same verifier check different kinds of work?

Vitryc 0.3.0 · synthetic research notebook · 26 December 2026

**Yes, for policies expressible as a conjunction of the seven supported comparisons.** The engine verifies conditions; it does not learn a policy, identify which source is trustworthy or prove what happened outside the supplied scope. The original invoice verifier remains a separate reference for payment-specific semantics. This is not a replication of the earlier reported PoC.

## Reproduce it

After `docker compose up --build -d --wait`, open http://127.0.0.1:8765/ or use the CLI:

```bash
docker compose run --rm lab experiment22h
docker compose run --rm lab experiment27
docker compose run --rm lab experiment33
docker compose run --rm lab experiment36
docker compose run --rm lab benchmark
docker compose run --rm --build dev
docker compose run --rm dev vitryc reports --check
```

Substitute any experiment number below, using lowercase letters. The CLI, dashboard and report writer share `vitryc/studies/experiments.py:EXPERIMENTS`. `reports/` contains deterministic snapshots. `benchmark` times local execution separately because clock readings vary. No reviewer outcomes are included.

## A new domain without a code change

Paste this in **Policy playground**. The room-booking example is not registered in the simulator. The engine knows nothing about venues.

```json
{
  "rules": [
    ["Check room capacity", "le", "booking.guests", "venue.seats"],
    ["Approved event location", "in", "booking.room", "permit.rooms"]
  ],
  "evidence": {
    "booking.guests": 80,
    "venue.seats": 80,
    "booking.room": "North",
    "permit.rooms": ["North", "West"]
  }
}
```

- The document above is clear. With 81 guests it violates capacity. Omit `venue.seats` and it becomes unknown. Change the room to `South` while capacity is missing and a violation is still established.
- Run `docker compose run --rm lab evaluate examples/transfer.json` or `docker compose run --rm -T lab evaluate - < my-policy.json`. The equivalent HTTP call is POST `/evaluate` with `Content-Type: application/json`. A caller-provided policy is an experiment, **not** trusted authorization.
- Rule syntax is `[description, operator, left_field, right_field]`. Names are literal keys; dots do not navigate a document. Use `eq` and `ne` for like-typed identifiers or integers; `le` and `lt` for integer comparisons; `sum_le` for a list of amounts against an integer; `in` for an identifier in a list; `subset` for two identifier lists. Nonnegative integers only. No arbitrary expressions, code execution or implicit string conversions. Missing means omit the key, not null. Empty lists assert a known empty set or sum. Each supplied list must be authoritative and complete. Rules cannot establish that precondition.
- `vitryc/rules/policy.py:evaluate` sees only the rules and visible evidence. Every rule must pass for clear. A single contradicted rule establishes violation. Otherwise an unresolved rule means unknown. Type errors are rejected. A decisive violation stops retrieval but the output still identifies other incomplete checks.
- The separate `vitryc/studies/transfer.py:choose` searches the read orders in the finite example domain. It never receives the true answer. Each response partitions possible histories; it recursively chooses the lowest sum of remaining costs. The objective is **expected cost under equal weights**, not worst cost. Only `evaluate` can settle a case, even if every sampled answer would pass. Sample options are possibilities, not proof of completeness.

To extend the simulator as well as the verifier, add a profile to `vitryc/studies/policies.json`: `name`, `question`, `rules`, `known`, `options`, and explicit `prices` by key. Give each lookup its own finite list of possible responses. Keep it small: three reads with two responses each is the tested shape. Add a reference function in `tests/studies/test_transfer.py` independent of the evaluator, then register a new report in `vitryc/studies/experiments.py`. The frozen six-domain pilot does not grow automatically.

## Phase I · Acquisition under imperfect conditions

| PoC | Question, test and scope |
| --- | --- |
| [22H](../reports/three-sources-22h.json) | Three sources: compare workflow release, shipment and order identity. Costs are 6, 1 and 3 arbitrary units. Compare declaration order, cheapest first, adaptive, exhaustive reads and the best single order chosen after the fact. |
| [22I](../reports/failures-22i.json) | Inject timeout, partial coverage or refusal on the manifest. Keep that fact missing. A separate release-before-approval breach can still settle the case. Fall back to the cheapest remaining read; no retries or learned outage model. |
| [22J](../reports/authority-22j.json) | Compare conflicting refund instruments. Equal top-ranked sources cause unknown. The configured preferred source changes the finding. Authority is an external assumption, not learned from events. |
| [22K](../reports/repricing-22k.json) | After checking the budget, change remaining vendor and reviewer prices. Replanning changes the second lookup. The observed price change is not forecast. |
| [22L](../reports/restrictions-22l.json) | Withhold permission for the field diff. No call to it occurs. Two worlds remain unresolved and share the same visible facts but have opposite full verdicts. The hidden pair is evaluator-only synthetic ground truth. |
| [22M](../reports/overhead-22m.json) | Vary the planning charge per case. The workflow and delegation save 0.75 units per case against the better of two naive baselines, but nothing against the best static order. `benchmark` measures actual elapsed time separately; do not mix microseconds and cost units. |

## Phase II · Transfer without domain branches

| PoC | Distinguishing violation | What the lab still assumes |
| --- | --- | --- |
| [23 Refunds](../reports/domain-23.json) | Two individually small refunds exceed the charge by one cent. | Complete deduplicated amounts for the same charge. |
| [24 Procurement](../reports/domain-24.json) | A requester approves their own purchase. | Stable requester/reviewer identities and one budget scope. |
| [25 Record changes](../reports/domain-25.json) | A permitted city update also changes the credit limit. | Authoritative diff and bound base revision. |
| [26 Communications](../reports/domain-26.json) | One extra recipient falls outside the permit. | Confirmed delivery list; this does not prove delivery to every intended recipient. |
| [27 Workflow](../reports/domain-27.json) | Shipment precedes release or the order IDs disagree. | Comparable event clocks and a scoped sequence, not a general process graph. |
| [28 Delegation](../reports/domain-28.json) | A child grant expands the parent's allowed actions. | A bound parent/child pair, not identity verification or an arbitrary chain. |

Each profile enumerates eight histories. Each domain has **one clear and seven violating** in this deliberately breach-heavy design. The tests compare complete verdicts and early stops to separate, hand-written predicates, not just to the same verifier. They also mask every subset of the three fields and check that a definitive finding cannot contradict its full history. These are software checks on specified examples, not independent real-world validation or zero-shot model generalization.

## Phase III · Does planning earn its cost?

[29](../reports/reconstruction-29.json) reconstructs a workflow from scoped events in both orders, including a duplicate, an unrelated event and an untrusted record. [30](../reports/revisions-30.json) snapshots facts and explicit rules, then changes an inclusive budget boundary to exclusive. Historical replay stays clear; the new policy fails. The model names are metadata only, not two different trained models. These snapshots do not authenticate event origin or detect malicious tampering.

[31](../reports/minimization-31.json) models source-side projection. A stale revision alone establishes a breach; the other fields, including synthetic private notes, are unnecessary. This presumes the provider actually supports that projection. [32](../reports/strategies-32.json) and [33](../reports/effort-33.json) compare the same 48 cases. All baseline strategies use the same verifier, permission set and source responses. Lookup cost is a sum of prices, not dollars, wall time or human effort. Full lookup is not a measurement of production logging or retention costs.

| Strategy | Reads | Cost units |
| --- | ---: | ---: |
| Always collect all three | 144 | 480 |
| Stop on verdict, declaration order | 84 | 348 |
| Stop on verdict, cheapest first | 96 | 240 |
| Adaptive search | 84 | 228 |
| Best fixed order per domain in hindsight, stop on verdict | 84 | 228 |

All 48 complete cases were decided with no disagreement. **The pilot does not justify the added complexity of online planning over a well-chosen fixed order.** The fixed-order reference is selected in hindsight by scoring all six permutations for each profile, not a deployable estimate of future performance. The earlier human pilot is separate. No investigator-time improvement has been established.

[34](../reports/scaling-34.json) enumerates up to 1,024 full records for ten binary fields and reports the theoretical factorial count of static orders. It does not search all ten-field policies. The `benchmark` command times the three-source workflow end to end in-process, with warmup and seven repeats, including planner execution but excluding provider delays. [35](../reports/inference-35.json) uses a real, tiny multinomial naive Bayes text classifier trained from six synthetic vocabulary lists. It suggests a profile; a mismatch with the externally bound profile or an ambiguous prediction causes abstention. Identical text is paired with opposite execution histories. A vocabulary smoke test is not a Qwen reproduction, LLM evaluation or evidence that the classification generalizes.

## 36 · A deliberate counterexample to fixed ordering

[Inventory](../reports/inventory-36.json) was designed **after** the pilot, not held out. Require `reserve ≤ count ≤ capacity`. Count costs 1 unit, either bound 4. Count is 2 or 8, reserve 1 or 4, capacity 6 or 10. The eight combinations are equally weighted. For low stock the reserve can immediately expose a violation. For high stock the capacity can. A passing first bound never substitutes for checking the second.

| Method | Reads | Cost across eight worlds |
| --- | ---: | ---: |
| All records | 24 | 72 |
| Best single order with early stopping | 22 | 64 |
| Adaptive search | 20 | 56 |
| Hand-written branch at count 5 | 20 | 56 |

The 12.5% reduction versus the best fixed order vanishes against a simple conditional rule. The engine **derives** the branch from the policy and sample responses without a stock-specific planner. It does not beat a person who already knows the right branch. All four clear and four violating outcomes are checked against the direct inequality. Next discriminating test: have another person supply unseen policies, source costs, frequencies and missingness; compare total setup plus per-case effort against a tuned conditional checklist before adopting online search.
