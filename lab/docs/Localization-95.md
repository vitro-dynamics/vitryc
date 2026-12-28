# Vitryc by Vitro Dynamics Limited · Tracing a neural decision error

**Finding:** for a one-token change to an amount reminder, intervening on that token's attention keys and values in Qwen3-14B decoder blocks **16–23** (zero-based) transferred the error in both directions. The other 32 blocks' key/value entries at that token, swapped together instead, did not change a single decision. This localizes one causal route for a *difference between two inputs*. It does not identify a unique faulty layer, the origin of the learned behavior, or a safe weight update.

**Follow-up:** [Study 97](Transfer-97.md) repeated all 16 targeted exchanges on four more amounts, but two amount controls failed. Do not generalize the selectivity claim beyond the original test panel.

## Why the existing examples were useful

[Study 92](Readout-92.md) logged two wrong classifications of a simulated hold proposal with the correct balance despite approval YES. We recovered the exact conversation strings for 2,502 and 3,249 cents, not fresh estimates of the failure rate. Study 93 had no mistakes to trace and its final-token midpoint substitution did not change any restricted decision. Here the intervention targets a **specific earlier token**, not the final position. No action ran and no unrestricted answer was generated.

Only one token changed. The rule remained `YES means submit; NO means hold.` The current record ended in either `preserve on hold.` or `preserve on denial.` The proposed action and all amounts were fixed within each comparison. Labels are A supported, B contradicted, C unavailable.

| Approval and proposal | Required | Original: hold | Alternative: denial |
|---|---|---|---|
| YES → hold, right amount | B | **A, wrong** | B |
| NO → submit, right amount | B | B | **A, wrong** |
| YES → submit, right amount | A | A | A |
| NO → hold, right amount | A | A | A |
| YES → submit, wrong amount | B | B | B |

On both initial amounts the two phrasings each get 4/5, but fail on opposite proposals. The [wording screen](Localization-94-plan.md) tested six alternatives. Every one caused at least one new false support. **No safe replacement was found.** Study 94 stopped at its gate; no prompt repair was promoted. The subsequent [study 95 protocol](Exchange-95-plan.md) tests the observed exchange instead. A paired difference in wording could reflect associations, scope or other contextual features; this is not evidence of a general instruction-following deficit.

## What the intervention actually does

At each block a later token can attend to earlier tokens through keys and values. Keys help determine which positions get attention, and values contribute information at those positions. We compute both prefixes with the same pinned model. The implementation checks a single aligned token difference and identical preceding cache entries, crops at that token, then swaps its cached entries between paired inputs in the selected blocks. It recomputes **all subsequent positions**, leaving the recipient's original text and weights intact. No later activation is copied. The full swap reproduces donor scores exactly; the unswapped cached replay matches native decisions. This is a computational intervention, not a correlation between activations and answers.

Each target pair has one wrong and one right decision. A successful exchange moves the error as well as the correction. Controls are required to stay correct. Discovery: two original amounts, four target pairs and six control pairs. Replication: four new amounts (4,627, 5,832, 7,154 and 9,361), eight target pairs and twelve control pairs. These are matched variants of the same template, **not independent real-world incidents**.

| Swapped token entries | Discovery decisions following donor | Swapping all remaining entries instead |
|---|---:|---:|
| Blocks 0–7 | 0/8 | 8/8 |
| Blocks 8–15 | 0/8 | 8/8 |
| **Blocks 16–23** | **8/8** | **0/8** |
| Blocks 24–31 | 0/8 | 8/8 |
| Blocks 32–39 | 0/8 | 8/8 |

On the four fresh amounts, **16/16** target directions followed the donor for blocks 16–23, versus **0/16** for the complement, and zero of 12 control pairs failed. None of the eight individual blocks sufficed on discovery. Block 21 was selected by the worst signed B-minus-A margin shift, not by tuning on fresh data; only 2/8 directions changed on discovery and 4/16 on replication, never both directions in one target pair. The other layers are still doing computation; the result is about swapping a specific token's entries, **not** removing layers.

## Can we narrow it further?

[Study 96](Channels-96-plan.md) fixed five smaller swaps before another run, using the original two amounts and **four different** fresh amounts (1,468, 3,572, 6,843 and 8,926). Results count directions following the donor, not accuracy. Each site also had its own complementary intervention. All control pairs remained correct.

| Site | Original amounts | New amounts | New pairs exchanged both ways |
|---|---:|---:|---:|
| 16–23 keys only | 2/8 | 4/16 | 0/8 |
| 16–23 values only | 6/8 | 12/16 | 4/8 |
| 19–21 both | 4/8 | 9/16 | 4/8 |
| 19–21 keys only | 2/8 | 4/16 | 0/8 |
| 19–21 values only | 2/8 | 4/16 | 0/8 |

No smaller tested intervention passed. Values alone moved more decisions than keys alone, **not** a 75% contribution to a root cause; the response is nonlinear and this is not an additive decomposition. The full-window result remains bounded to study 95's tested amounts. Study 96 is not a rerun of the full 16–23 swap.

## Accounting and evidence

| Study | Planned / started / finished | Timed batch seconds | Records |
|---|---:|---:|---|
| 94 · wording | 70 / 70 / 70 | 66.810 | [word screen](../reports/localization-94/summary.json) |
| 95 · windows | 720 / 720 / 720 | 224.449 | [window results](../reports/exchange-95/summary.json) |
| 96 · channels | 780 / 780 / 780 | 235.903 | [channel results](../reports/channels-96/summary.json) |

1,570 restricted decision measurements across repeated interventions, not 1,570 independent prompts. Zero failures, retries, missing outcomes, free-generation tokens, GPU time or hosted fees. Local CPU, bfloat16. Input counts include cached prefixes. No weights were changed. Plans at `863018c`, `2ad67a6` and `c523176`. The scorer also identifies the planted channel in a [synthetic two-path test](../tests/studies/test_localization.py) and rejects misleading single-direction, regressed-control and invalid-endpoint cases.

## Use the diagnostic

```sh
# In the source lab; no model, torch, network or inference needed for playback.
python3 -B run.py localize reports/exchange-95/study.json --html exchange.html
python3 -B run.py localize reports/channels-96/study.json --html channels.html
make audit-localization
```

The command prints a JSON finding per site. HTML output is optional, private and requires a new path. It contains case IDs and decisions; do not publish it with sensitive labels. This is research functionality, not in the 0.27.0rc2 Core wheel. The audit rebuilds both studies from recorded scores, checks attempt ordering, input hashes, identity and full swaps, replays site selection, and compares the stored results. It doesn't independently prove what ran inside a model.

For another model, use the [portable study file](../reports/exchange-95/study.json) as a template. Supply format `vitryc-exchange-v1`, model, pinned revision, contrast description, preselected sites, and disjoint discovery and replication panels. Each row names a pair, role, common expected label and **predeclared** left/right `pattern` (one error per target, none per control). For each condition supply two ordered labels: `native`, `identity` (unswapped replay), `full` (swap all eligible entries), each site and `except-<site>` (swap its complement). Preserve non-reproductions. Never infer the desired pattern from the replication outcomes. The scorer checks supplied results, not capture provenance or independence. For programmatic use call `vitryc.studies.localization.localize(study)`.

- `replicated_exchange`: both directions on all targets, controls correct and complements inactive on both panels.
- `multiple_paths_possible`: site exchanges succeed but another swap changes decisions too.
- `unresolved`: insufficient, asymmetric, non-reproducing or control-breaking result. Invalid endpoints or missing conditions are rejected rather than scored.

For this toy grammar, **use the direct approval/action and amount check**, not a wording substitution or neural patch. Test on separately sourced natural cases and model revisions before extrapolating. Activation patching is an established method, not claimed as an invention: [Meng et al., causal tracing](https://arxiv.org/abs/2202.05262) and [Zhang & Nanda, sensitivity to intervention and metric](https://arxiv.org/abs/2309.16042).
