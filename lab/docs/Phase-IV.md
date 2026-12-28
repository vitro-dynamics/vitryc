# Phase IV · Authority chains and compiled investigations

Vitryc 0.4.0 · 26 December 2026 · synthetic software experiments

## Two different questions

1. **Who authorized this reported effect?** The chain tracer starts at an effect and follows parent references to a root grant. A valid reference chain is evidence of recorded lineage, not proof of physical causation.
2. **Which observation should we request next?** The strategy compiler receives a rule and a finite description of possible observations, not a completed case. It produces a decision tree before seeing any trial labels. It does not control a live source.

These are separate PoCs. The compiler does not yet discover missing graph edges, request access or call the chain tracer. No service acts on the result.

## Try the chain

With Compose running, open http://127.0.0.1:8765/chains. The default case omits D1. Click **Simulate receiving D1**, then restore the original case. The button appends an example response only to the exact built-in missing-link case. The editor is not persisted.

```text
G1  operations → planner           pack, ship     [100,200)
D1  planner → dispatcher           ship           [110,180)
D2  dispatcher → warehouse         ship           [115,170)
A1  warehouse executes ship        parcel-13      125
E1  destination records ship       parcel-13      130
```

The JSON in `examples/chain.json` is the complete trace. POST it to `/chain` or run `docker compose run --rm lab chain examples/chain.json`. The `claim` supplies an external scope, unique effect ID, expected root issuer, target and action. Within that scope each ID identifies one immutable event across sources. `vitryc/authorization/chains.py` maps each event kind to accepted simulated sources. Source names are not authenticated, and changing the claim changes the question. Do not use this as an authorization service.

- The effect references one action. Its parent can be a grant or a delegation. Zero or more delegations must connect to a grant. Each issuer must be the preceding grantee. Every action and target must remain in scope, child validity cannot extend past the parent, and execution must be inside every half-open interval. Equal ordering timestamps are allowed; expiry is exclusive. Destination confirmation may arrive after expiry.
- The tracer follows IDs, not input positions or nearest timestamps. It rejects cycles and wrong parent kinds as violations of this trace contract. It ignores unrelated scope and unrecognized sources for known kinds. Equal copies collapse. Contradictory accepted copies stop traversal at an unresolved link. A missing link does not prove an action was forbidden.
- A directly established breach can settle the claim even when an earlier link is missing. A clear finding covers only this effect; it does not establish that there were no other effects. No revocation feed, source authentication, independent time calibration or completeness proof is modeled.

## Experiment ledger

The CLI commands are `docker compose run --rm lab experiment37` through `experiment44`. The same JSON is available at `/experiments/37` etc. For code see `vitryc/studies/phase4.py`, `vitryc/authorization/chains.py`, `vitryc/rules/policy.py` and `vitryc/rules/strategy.py`; the regression suite is `tests/authorization/test_chains.py`.

| PoC | Implementation and result |
| --- | --- |
| [37 · Compile](../reports/synthesis-37.json) | Compile the shipment policy from four binary sources. Read mode first, then request either approval or weight. No branch in the compiler names a business domain. |
| [38 · Conditional rules](../reports/nested-38.json) | Support `all`, `any` and `if`. The tests compare all 81 partial assignments of the shipment example with a separate direct predicate over the compatible full assignments. |
| [39 · Join](../reports/joins-39.json) | Compare intact, incomplete and noisy histories. Removing D1 produces unknown; unrelated reports and redelivery do not change an intact path. |
| [40 · Conflict](../reports/disagreement-40.json) | Two accepted sources disagree on the destination target. Enumerating the two supplied alternatives yields clear and violation. The original stays unknown. This is a set of possible statuses, not a probability estimate. |
| [41 · Exposure](../reports/exposure-41.json) | Cost-first vs exposure-first vs no permission to read the manager decision. The restricted strategy leaves four of 16 cases unknown and never asks for the forbidden source. |
| [42 · Multi-agent lineage](../reports/lineage-42.json) | Ten scoped traces exercise grant expansion, the wrong actor, expiry, chronology, cycles, conflicting reports, wrong target and redelivery. Explicit recorded dependencies only, not causal inference. |
| [43 · Baselines](../reports/playbooks-43.json) | Score 16 histories against a direct predicate, all 24 unconditional orders with early exit, a hand-coded branch and a priority list that skips irrelevant fields. |
| [44 · Transfer](../reports/challenge-44.json) | A fresh model created and manually labeled a different policy after the solver was frozen. The author-designed booking control is reported separately. |

## Writing a policy or testing a strategy

A comparison is `[description, operator, leftField, rightField]`. See [the operator reference](Generalization.md). The original flat list remains a conjunction. A tree uses `{"all":[...]}`, `{"any":[...]}` or `{"if":[condition,then,else]}` with nested comparisons or groups. Use `evaluate` with `{rules,evidence}` for a single query. The root status is authoritative: `checks` lists all leaf comparisons, including conditions and inactive branches. A false condition selects the alternative; it is not by itself a policy violation. If the condition is missing but both branches have the same definitive finding, that finding is retained. Otherwise the rule conservatively stays unknown. This is not a complete logical solver for correlated unknowns.

```bash
docker compose run --rm lab strategy examples/shipping.json
docker compose run --rm lab strategy examples/shipping.json --objective exposure
docker compose run --rm lab challenge examples/challenge.json
docker compose run --rm lab challenge vitryc/studies/blind.json
```

`strategy` takes `{rules,known,sources,permitted}`. Each source has two distinct `choices` and nonnegative integer `cost` and `exposure` fees. `permitted` is an explicit allowlist. Use one to five sources. The compiler enumerates the full Cartesian product with equal weights. It memoizes partial decisions, compares stopping with every permitted relevant read, and minimizes, in order: unresolved histories, selected total fee, other fee and reads. A response follows the branch at the same index as its value in `choices`. Unknown outcomes can remain at leaves. The simulator never infers an unseen fact simply from sample frequency. No correlated prior, partial response, retry, network cost or source-specific delay is modeled here.

`challenge` takes `{model,trials}`. Each trial has `answers` for every modeled source and a separately supplied full-history `expected` label. The compiler is given only `model`. Trial answers are validation data, not a permission to query a provider. Wrong clears, wrong violations and unresolved cases are reported separately. Don't use the same scored cases to claim independent transfer again after tuning.

## Findings and limits

### Shipping: two objectives, different reads

Rush shipments require manager **or** duty officer approval. Standard shipments require weight ≤ 50. Across all 16 modeled histories, the cost-first plan averages 3.25 cost and 3.25 exposure units per case. Exposure-first requests the duty officer before the manager, reducing exposure to 2.25 while increasing cost to 3.75. Both make 2.25 reads per case. Exposure is an invented fee, not a privacy guarantee or measure of personal data.

| Strategy | Reads | Cost | Exposure | Wrong / unresolved |
| --- | ---: | ---: | ---: | ---: |
| Best unconditional order with early exit | 48 | 68 | 96 | 0 / 0 |
| Generated cost-first tree | 36 | 52 | 52 | 0 / 0 |
| Hand-written conditional procedure | 36 | 52 | 52 | 0 / 0 |
| Declaration order, skip irrelevant fields | 36 | 52 | 52 | 0 / 0 |

The simplest relevance-aware checklist ties the generated procedure. The experiment shows derivation of a useful procedure, not a unique financial benefit. Planning and authoring time are not in the fee totals.

### Frozen transfer: dog daycare

The policy evaluator and solver were committed at `31b4dbc` before an independent Claude Opus 5.6 helper was asked to author a four-source policy, avoiding the existing domains. The helper received the input schema, was instructed not to read the implementation or run the engine, and supplied all 16 labels. The original JSON is `vitryc/studies/blind.json`, SHA-256 `631fcb6428b67214564d5dfca444cab9cd2405d5ed86ddb3291cf740c7576f5f`. The synthetic rules concern handler availability, heat, temperament and coat. They are an invented software fixture, not animal-care guidance.

First run: 7 clear, 9 violation, no wrong or unresolved answers. Of 42 reads, 16 were heat, 16 staffing, eight coat and only two temperament. The total cost was 84. A post-hoc search over all 24 fixed priorities **with relevance skipping** also reaches 84. These labels test transfer to one new model-authored policy within a supplied language. They are not a human benchmark, proof of novel reasoning or real operational data. The fixture is now public to the implementation and should be treated as a regression case going forward.

**Next test:** freeze both the evaluator and a simple skip-aware checklist before receiving new policies. Measure setup time, total read fees, planner CPU time, incorrect decisions and unresolvable cases on the same observations. Include failed source reads and cases outside the finite response model. Keep the simpler procedure if the added complexity does not lower total investigation effort.
