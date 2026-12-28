# Five language checks · Studies 126–128

**The assisted route got all 60 claims right on the final synthetic panel. The interpreter alone passed two of five gates.** These are different results. The [predeclared secondary method](Prose-128-plan.md) lets a local Qwen3-4B answer a specific proposed claim when the interpreter has no reading. It does not make those nine missing readings into verified records. No automatic authorization or change to Core.

## Last untouched panel

Six subjects per group, each paired with a true and a false claim. Only these 30 subjects were new to the last method. The domain and the location of the blank are given. The interpreter uses the evidence and question without either claim, then calls structured operations or compares a value. Qwen instead gets the evidence and one completed claim, not the alternative. Neither route gets the gold label.

| Group | Interpreter correct | Claims withheld | Qwen alone correct | Assisted correct |
|---|---:|---:|---:|---:|
| Badge custody | 12 | 0 | 10 | 12 |
| Time windows | 12 | 0 | 8 | 12 |
| Missing fields | 2 | 10 | 12 | 12 |
| Prerequisites | 6 | 6 | 11 | 12 |
| Software rules | 10 | 2 | 12 | 12 |
| **Total /60** | **42** | **18** | **53** | **60** |

The interpreter returned the exact reference answer for 21/30 subjects and withheld nine. In particular: a table can declare cents just once; tasks can be described as a sequence rather than individual prerequisites; a build can “qualify” rather than be accepted. These remain failures on the primary criterion. The model made four false supports and three false rejections on its own. All seven occurred where the interpreter supplied an answer. This separation is encouraging, not evidence that errors must be complementary on another sample.

The initial [comparison](../reports/prose-128/summary.json) routed saved full-batch predictions without looking at correctness. Then the [sparse execution](../reports/prose-128/sparse/accounting.json) actually sent just the 18 withheld claims through the same local model. All 18 classifications agreed with the full run. This checks batch behavior on the same data, not fresh confirmation. Input order is not a feature: the model sees one prompt at a time within a length-sorted batch. No per-question model selection or discarded calls.

## What did not transfer

| Frozen revision | Corrected 123 /96 | Earlier 126 /60 | Earlier 127 /60 | Its own new test /60 | False supports / false rejects / reviews on new test | Short reasoning /60 |
|---|---:|---:|---:|---:|---:|---:|
| [126](Prose-126-plan.md) |96|–|–|16|2 / 2 / 40|47|
| [127](Prose-127-plan.md) |96|60|–|28|0 / 0 / 32|53|
| [128](Prose-128-plan.md) |96|60|60|42|0 / 0 / 18|53|

These rows use different panels. They are **not** a paired improvement estimate. The full twelve-domain 96/96 is a development regression: reuse the frozen corrected 123 ledger for the seven other domains and apply the new interpreter on the remaining five. The 126 and 127 panels became development data only after their failures. [126](../reports/prose-126/summary.json) missed coordinated swaps, shared field units and verbal day counts. [127](../reports/prose-127/summary.json) missed collective pronouns, no-change statements, explicit roots, complementary rules and repeated quantities. We stopped after 128 as planned. The cases come from separate AI authors with short briefs and no repo access, not a customer or blinded human trial. Six subjects per group are far too few for a deployment threshold. The English transcribers are heuristic: ignored qualifiers, ambiguous record ownership and unsupported constructions can still yield convincing wrong answers. Contradiction tests cover a few known cases, not the whole language.

## Reproduction and cost

`make audit-domains` verifies the plans, prompt hashes, log order, scores and sparse replay offline. Source entries: `tools/model_checks/measure_{126,127,128}.py`, `hybrid_128.py`. Panel and method commits respectively: `c4f13e3` after `180771b`, `3e832bf` after `bc3d926`, `2dab112` after `f58f13b`. No training. Qwen3-4B local revision `1cfa9a7208912126459214e8b04321603b3df60c`, four CPU threads, BF16, greedy, 80-token limit plus forced A/B when needed. The three full runs each planned/started/finished 60 calls; sparse planned/started/finished 18. Zero failed, missing, retried, refused or provider-blocked calls; zero hosted spend and no GPU. Forced readouts 2 / 2 / 1 / 0; summed timed batch seconds 135.216 / 145.793 / 145.994 / 30.608. Logged input plus generated tokens 9,677 / 9,947 / 8,932 / 2,487, excluding extra forced-readout prompt processing. Wall times exclude model loading; these runs do not establish production speedups.

```python
from pathlib import Path
from tools.model_checks.hybrid_128 import Question, route

checks = [Question('software', 'Accept builds above 41.', 'Build 41 is {}.', 'accepted')]
print(route(checks, Path('new-private-run')))
```

Use Python 3.13 in the full checkout, trusted synthetic inputs and a new private directory. Default `infer=False` preserves abstentions. `infer=True` requires the pinned local research environment and writes potentially sensitive generations. A `Finding` identifies `interpreter`, `model` or `review`; a model verdict is not a source. To test business decisions use [structured review](Review-SDK.md) on authenticated inputs and an external, operator-approved reference set.
