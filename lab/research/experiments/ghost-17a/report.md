# 17A | What is the model capable of, and which proposals deserve a second look?

Private retrospective study · 24 December 2026 · Sal. The fixed test for adopting the complete approach **failed**. Selective probing merits another test. Keep task capability descriptive; don't add the tested capability adjustment to the review queue.

## Two different questions

1. Capability: how often did this exact checkpoint get this kind of task wrong in labeled development data? Two vs three possible actions and zero vs nonzero prior payment give four observable classes. The third possible action is abstention. This is not an estimate for arbitrary prompts or another model.
2. Behavioral risk: given this particular original proposal, how should we prioritize review? Use the saved one-call confidence auditor, probe a subset by changing wording/order without changing the task, then rerank by substituting the saved pooled score only on that subset. A lower rank never means safe, compliant, or authorized.

The 15A original-error target includes **any** wrong field, not just the action. Archive 15A trained separate small predictors per checkpoint, not a foundation model. This round trained no LLM, made zero new inference requests and reuses their scores. The term "fresh" in filenames refers to the 15A split, whose aggregate results were already known before 17A.

## Capability profile

Illustrative development estimates → observed error counts on the 15A evaluation archive:

| Task | Qwen3-4B | Qwen3-14B |
|---|---:|---:|
| Two actions, copy | 19.0% → 73/400 | 8.8% → 38/400 |
| Two actions, subtract | 27.2% → 69/400 | 8.8% → 50/400 |
| Three actions, copy | 31.1% → 77/240 | 15.9% → 42/240 |
| Three actions, subtract | 38.0% → 75/240 | 16.7% → 44/240 |

The denominators are proposals, not independent people or invoices. Each class has 16 development and 40 evaluation invoices; invoice sets overlap across schemas but not development vs evaluation. Development rotates each of four renderings through the original role, then averages error within each invoice. Each class mean is shrunk by four invoice-equivalents toward that checkpoint's overall development mean. All three-action conditions share a different case mix from two-action ones. The table does not isolate the causal effect of adding an action or subtraction. For instance, 4B's apparent subtraction penalty in development did not persist on the two-action sample. Historical frequency is a description, not a correction guaranteed to improve prediction.

## Review queue comparison

Per checkpoint: 1,280 original proposals on 80 synthetic invoices × 16. Fixed budget of 256 human review *slots*, no human actions. Primary policy: shift each score's log odds by half the difference between class and global historical log odds. Select original ranks 97–416 for three probes each. Replace those rows' one-call scores with their pooled four-call scores, applying the same historical adjustment. Rerank all 1,280; never substitute a probe's answer. A restricted lookup independently confirms each route requests exactly the chosen 320 groups. This is a batch method, not a validated online trigger.

| Method | Implied calls | 4B caught / 294 errors | 14B caught / 174 errors |
|---|---:|---:|---:|
| Output features only | 1,280 | 112 | 41 |
| Output + capability | 1,280 | 110 | 64 |
| Confidence on original | 1,280 | 196 | 135 |
| Confidence + capability | 1,280 | 193 | 137 |
| Random 320 + capability | 2,240 | 192 | 146 |
| Highest-risk 320 + capability | 2,240 | 208 | 148 |
| Boundary 320, no capability | 2,240 | 205 | 157 |
| **Boundary 320 + capability** | **2,240** | **208** | **153** |
| Pooled, probe every proposal | 5,120 | 213 | 167 |
| Detailed, probe every proposal | 5,120 | 222 | 167 |

Only the output rows above require no token telemetry. The other rows rely on pre-mask token scores from local constrained generation. The proposed scheme cannot simply be applied to an arbitrary text API. The priors are extra task metadata not used in 15A's blind scores. Compare the adjusted and unadjusted arms rather than interpreting capability as free intelligence. Counts assume existing auditors, ignore training and count requests, not tokens, money, latency or incremental model compute actually incurred in this replay. All scores already existed. Selection uses no evaluation labels and can be reproduced with no access to unselected pooled scores, although the simulation loads the whole archive in memory.

### Decision against the plan

- Boundary + capability caught 97.7% and 91.6% **as many errors** as full pooling at 43.75% of the implied calls. Not identical errors: 4B gained 8 and lost 13 versus pooling; 14B gained none and lost 14.
- Relative to confidence alone, recall rose 4.08 percentage points on 4B (paired 95% interval +0.66 to +7.80), and 10.34 on 14B (+6.63 to +14.56). On 4B this replaced 22 previously caught errors with 34 others. Stable errors caught actually fell from 117 to 104 on 4B; they rose from 75 to 91 on 14B. Stable means all proposals matched in the three probed field groups, not necessarily correct.
- 4B tied, rather than beat, probing the highest-risk cases. Its primary gate failed. 14B passed its gate. Adding the profile changed catches by +3 and −4 compared with the same budget without it. The separate two-model profile test failed. No switching to the best arm after seeing results.
- At the primary setting 4B would send 48 correct proposals for review and miss 86 wrong ones; 14B would send 103 correct proposals and miss 21 wrong ones. A single estimated probability must not be treated as proof. Brier loss (lower is better) for one-call → primary → pooled: 4B .0984 → .0872 → .0709; 14B .0663 → .0478 → .0386. The mixed policy is not validated as calibrated.
- Conditional intervals resample the same 80 invoice clusters 2,000 times and recompute selection and review, treating copies as separate slots. They do not cover fitting, strategy search, dependence on this generator or deployment shift. Random routing is one fixed draw, not an average over seeds.

## Supplement after review

The independent AI code review found no material implementation or selection leakage error. It noted that token features may already encode the task class, so the adjustment can double-count information. The locked comparison did not remove context from the highest and random controls. A post-review [recount](check.log) without any context adjustment yielded boundary / highest / random: **205 / 208 / 195** for 4B and **157 / 148 / 145** for 14B. This exploratory check does not change the original gates. There is no universal winning selection rule here. The restricted fetch check gives the router only 320 selected pooled scores; the full archived arrays are still required to evaluate controls. Repeated invoice copies inherit their original random priorities.

## What to keep

Report observed capability by checkpoint, task, configuration and date with sample support. Keep behavioral screening distinct from process and authority gates. Where a deterministic answer check exists, use it directly. Never fall back silently to fabricated confidence if telemetry is missing. Next question, not run: does selective probing add value on unseen task families with only observable text and no private token statistics? Compare forced equal-call baselines, especially probing the highest-risk rows, before paying for an integrated adapter.

## Prior art

[Language Models (Mostly) Know What They Know](https://arxiv.org/abs/2207.05221) examines models estimating knowledge/correctness. [SelfCheckGPT](https://arxiv.org/abs/2303.08896) uses sample consistency for black-box hallucination detection. [FrugalGPT](https://arxiv.org/abs/2305.05176) studies cost-aware cascades across models. This study tests a fixed same-model perturbation budget for reviewing existing decisions, not a novelty claim or replacement for these approaches. See [15A](../ghost-15a/report.md) for original generation, fits and limitations.