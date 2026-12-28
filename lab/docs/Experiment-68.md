# Experiment 68 · Does branching beat a good checklist when reads have different prices?

**Occasionally, but none of the three policies passed the pilot gate.** Under the planner's own fair-bit assumption it beat the best fixed priority in 7 of 93 policy/price settings, tied in 86 and lost in none. All seven wins required an 8× surcharge on both the outer route and one other field. The best was 2.381%. Changing the workload produced much larger wins **and** losses.

[Protocol frozen at `dfc2183`](#protocol--frozen-before-measurement) · [implementation](../vitryc/studies/value_cost.py) · [checks](../tests/studies/test_value_cost.py)

## Protocol · frozen before measurement

Synthetic, exhaustive extension of [65](Experiment-65.md). No traces, timing or money. For each policy enumerate all 32 binary histories in the following field order. Label independently by the stated Boolean expression (true clears):

- **Fast track** (65): if fast then unit OR acceptance, else approval AND build.
- **Nested release**: if production then (if emergency then commander signoff else board approval), else tests.
- **All required** (negative control): lint AND unit AND acceptance AND approval AND build. With uniform inputs this should tie a good fixed order. Fast track at unit prices under uniform inputs should reproduce 65's tie.

Charge one unit per read, then raise **every** singleton and every pair of sources in turn to 2 or 8 units (31 price schedules per policy). No retries, denials, exposure fee or missing answers. Use `vitryc.strategy.compile_plan` (cost, default observed semantics, declaration-order ties) and `follow`. Compare with **all 120** fixed priorities using the same `policy.evaluate` early stop and skipping irrelevant fields after each read. Minimize total cost, then reads, then declaration-index order. Check every method against the independent labels; any error or unknown blocks a positive finding.

Use exact product weights, not random samples. Fit both methods once per schedule under independent fair bits. Freeze them and rescore under rare vs frequent first-field truth (10% vs 90%), other checks 90% true except approval and commander 80%, emergency 10% (board approval 80%). Also show the best fixed order refit in hindsight to each mix. These are stress assumptions, not prevalence estimates.

Compare weighted cost and reads per case; pool schedules equally within each policy/mix (ratio of sums). Report wins/ties/losses and extremes, not just a favorable setting. **Kill rule:** retain a policy for a priced-read pilot only if the planner cuts pooled cost by at least 10% vs the frozen best priority in **each** mix without any verdict regression. Otherwise prefer a checklist for that family. Do not call an isolated win robust. Planning, integration and maintenance costs are excluded, so even a pass only licenses further testing.

## Results

Means per case, pooled across all 31 schedules for each row. **P** = planner; **F** = priority fitted on uniform histories and frozen; **R** = fixed priority refitted to the scored mix (optimistic, not a forecast). Positive percentages mean lower planner cost. W/T/L counts **schedules** versus F, not cases. Percentages use unrounded totals.

| Policy | First bit | Cost P / F / R | Reads P / F | vs F | vs R | W/T/L |
|---|---|---:|---:|---:|---:|---:|
| Fast track | uniform | 5.145 / 5.161 / 5.161 | 2.633 / 2.536 | +0.312% | +0.312% | 4/27/0 |
| | 10% | 5.740 / 5.943 / 5.390 | 2.858 / 2.768 | +3.412% | −6.504% | 2/27/2 |
| | 90% | 3.770 / 3.997 / 3.744 | 2.272 / 2.205 | +5.680% | −0.699% | 2/27/2 |
| Nested release | uniform | 5.411 / 5.435 / 5.435 | 2.637 / 2.661 | +0.445% | +0.445% | 3/28/0 |
| | 10% | 4.447 / 4.526 / 4.312 | 2.249 / 2.262 | +1.736% | −3.138% | 3/28/0 |
| | 90% | 5.824 / 5.664 / 5.473 | 2.962 / 2.975 | −2.823% | −6.415% | 0/28/3 |
| All required | uniform | 2.502 / 2.502 / 2.502 | 1.938 / 1.938 | 0% | 0% | 0/31/0 |
| | 10% | 3.236 / 3.236 / 2.881 | 2.035 / 2.035 | 0% | −12.328% | 0/31/0 |
| | 90% | 8.065 / 8.065 / 7.876 | 3.977 / 3.977 | 0% | −2.408% | 0/31/0 |

All 2,976 planner traces and 11,520 fixed traces matched the independent labels; no unknowns. Fixed paths depend on priority and answers, not prices, so they were executed once and repriced. Both negative controls held: the conjunction always tied F, and fast track reproduced 65's 80 reads apiece over 32 equiprobable histories at unit cost. No 2× schedule broke a tie against F, even after shifting the mix.

### Why the extremes matter

- **Fast track, route and unit priced at 8, fast only 10%:** planner cost 5.678 vs 9.800 for F (42.061% lower). Acceptance passing lets the planner try approval and build; if both pass, both branches clear without paying for the route. If acceptance fails it asks for the route next. F asks for the route first. But simply prioritizing acceptance → approval → build → route → unit costs 5.696 on this mix. Almost the entire apparent gain disappears with a better checklist.
- **Nested release, production and board priced at 8, production 90%:** planner cost 15.178 vs 11.380 for F (33.374% higher). After a non-emergency answer the planner pays to check production, then usually pays again for board. F checks board and tests first after that answer, skipping production if both agree. With production at 10% instead, the same planner costs 10.138 vs 11.380. Fewer reads need not mean lower cost.

### Buyer decision

For a team paying different fees for evidence lookups, use a repriced, early-stopping checklist first. A replay can flag pairs of expensive sources worth investigating, not justify buying a planner on read savings alone. A stable advantage would need to survive a fresh workload with actual source prices, the team's tuned ordering, missing answers, correlations and the cost of running and maintaining the planner. The complete grid has no sampling error **within these assumptions**; the repeated weightings are not independent replications. Declaration-order ties and equal schedule weights are design choices, not estimates of customer behavior.

```sh
python -c 'import json; from vitryc.studies.value_cost import run; print(json.dumps(run(), indent=2))'
python -m unittest discover -s tests -p test_value_cost.py
```
