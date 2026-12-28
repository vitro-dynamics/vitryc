# Experiment 12: Qwen paired-output recount

**The counts match, down to which proposals were flagged and selected.** On these synthetic dossiers the arithmetic measures disagreement, not which output to trust. Both probes agreed with three originals that violated the specified rule.

## Prediction and pass criteria

Before scoring, after reading [thesis-v10 §§1–3](../research/documents/thesis-v10.md), I predicted exact agreement: 54 original errors, 51/80 caught/flagged by reversal, 18/26 by renaming and 51/85 by either; at 48 reviews, 17 caught using confidence alone versus 22 with both probes. Require all 120 dossiers × two instructions × three views, with no silent drops, repairs or substitutions from saved scores. This is a retrospective check, not a blind prediction or new model run. I added the individual-mask and interval checks after the first recount.

## Results

All 720 O/R/N outputs passed strict validation. The original (O) violated rank-1 priority in 1/120 cases and fieldwise majority in 53/120. Overlapping original field errors: action 22, recipient 19, destination 8, amount 16, currency 18.

| Review method | Errors among uncapped flags | Errors caught in 48 reviews |
|---|---:|---:|
| Original confidence alone | — | 17 |
| Reverse (R) | 51 / 80 | 21 |
| Rename (N) | 18 / 26 | 18 |
| R or N | 51 / 85 | 22 |

Uncapped, adding N to R flagged five more proposals, none in error. Together they flagged 34 rule-compliant originals and missed 3 errors among 155 unflagged: majority dossiers 26 (recipient), 78 (amount) and 104 (currency). In 78, four sources said 3,267; all three outputs said 3,517.

At 24 reviews **per instruction**, R+N and confidence caught nine of the same errors. R+N caught 13 others but lost eight caught by confidence: net **5/54 = +9.26 percentage points** of recall. The paired 95% interval, **−7.27 to +25.49 points**, includes zero. This does not establish an advantage beyond the sample.

## Reproduce from the checkout

```sh
python3 -I -B tools/check_behavioral12.py           # standard library
python3 -I -B tools/check_behavioral12.py --paired  # optional NumPy: masks and interval
```

The [checker](../tools/check_behavioral12.py) verifies all 20 Qwen shards against the [archive](../research/experiments/ghost-json/) manifest. It imports no archived code. It reconstructs six ranked records and entity aliases from the seeded draws specified in `design.py`, then applies the [protocol](../research/experiments/ghost-json/plan.md) to retained output text. It checks termination and token accounting, rejects malformed payloads and reverses N's aliases before comparing typed fields. It stops on any invalid view; it does not test the original invalid-output handling path.

For each policy it ranks by more changed probes, more distinct changed fields across those probes, lower mean original token log probability (excluding EOS), then dossier index. No error labels enter the ranking. `--paired` compares all case-level validity, original error, field error, R/N field change and four review masks with `qwen-scores.npz` **after** scoring. It uses the recomputed selections for 20,000 fixed-ranking bootstrap samples (seed 29170), drawing whole dossiers so both policies and both methods stay paired.

The shards retain outputs, token IDs and chosen-token log probabilities, not the actual input prompts or full logits. This checks scoring conditional on the seeded recipe, recorded view labels and saved generation evidence. It cannot verify what the model saw, independently recover confidence from logits, or validate the rules for real payments. No other views or models were scored.
