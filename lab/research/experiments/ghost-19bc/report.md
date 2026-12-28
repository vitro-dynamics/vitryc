# 19B/C | Same decision, different channel. Better model, worse frozen auditor.

**Private synthetic CPU test · 24 Dec 2026 CT.** A known channel reorder was exactly reversible in theory and recovered the readout on every test row. After real additional training, the model made far fewer mistakes, but a separately fitted, frozen readout changed its verdict on 7.98–14.31% of rows. It failed the 5% stability limit in every run. **Do not carry a channel number or error screen forward on the strength of model accuracy.**

## What was measured

An eight-input network must choose the sign of a trusted field. A hint agrees with that field 95% of the time during the first 48 steps. Six fields are noise. We then train all parameters for another 96 steps on the same rule but with an uninformative hint. Each evaluation has 2,048 fresh records, each shown twice with opposite hints (4,096 rows). A switch means the hint alone changes the model's binary choice. Evaluation is paired across snapshots, not 4,096 independent subjects. Five random seeds, not an estimate for other tasks.

The outside analyst fits a linear ridge readout of the trusted sign using 1,024 other paired records, hidden activations and independent labels. It is **not** trained to mimic the model or to predict errors. We also test flagging model/readout disagreements. Both share a representation; independent fitting does not make them independent witnesses. Here an observer who has the rule and trusted field can simply compute the correct sign on every row. That direct check beats the learned screen. [Protocol](plan.md) · [Code](run.py) · [Full metrics](results.json) · [Verification](README.md)

## 19B — Exact parameter change, not a training update: passed

For any input x let h = tanh(Wx + b), z = vᵀh + c. For a permutation matrix P set W′ = PW, b′ = Pb, v′ = Pv and leave c fixed. Since tanh acts coordinate by coordinate, h′ = Ph, and z′ = vᵀPᵀPh + c = z. Thus the sign decision, ties included, is unchanged in real arithmetic. The same argument works for any common pointwise nonlinearity. It is not a claim about arbitrary changes of basis.

If `order[new] = old`, then h′ᵢ = h_order[i], not necessarily hᵢ. For instance swapping two unequal entries changes both readings without changing z. A fixed point or equal activations can hide the change. Recover the original by looking up each old index in the inverse permutation: Pᵀh′ = h. This also restores **any** deterministic readout of h, including the frozen ridge score. The proof assumes a known bijection and all matching parameter changes, not just similar outputs.

We watched the largest mean absolute single-channel logit contribution on fit rows, then applied one randomly drawn derangement per seed. The stale readout used its old coefficients in place, without correcting the channel order.

| Seed | Watched index (0-based) | Same-index activation RMS change | Stale readout verdicts changed / 4,096 |
|---|---:|---:|---:|
| 1901 | 7 | 0.941 | 1,511 |
| 1902 | 21 | 1.005 | 2,677 |
| 1903 | 22 | 0.785 | 2,172 |
| 1904 | 19 | 0.965 | 1,058 |
| 1905 | 26 | 0.532 | 380 |

Zero identity drift, zero model flips and zero corrected readout flips across 20,480 rows. Maximum absolute numerical errors: logit ≤3.56e−15, corrected hidden entry ≤5.00e−16, corrected readout score ≤1.56e−15 (float64, gate 1e−10). The [offline verifier](../../../engineering/drift.py) checks the full parameter relation before returning an inverse lookup. Example: old channel 7 moved to 27 for seed 1901. This does not discover mappings or prove that captured snapshots are authentic.

## 19C — Continuation from the original, unpermuted network: failed audit gates

Optimization passed the positive control: held-out binary cross-entropy fell and accuracy rose by more than two percentage points in every seed. The task and test set stayed fixed; the training mixture changed. We did not isolate the effects of more steps from the changed mixture.

| Seed | Model before: accuracy % / loss / switches | After: same | Frozen readout accuracy % before → after | Readout sign changed % | Refit accuracy % | Shuffled accuracy % before → after |
|---|---|---|---|---:|---:|---|
| 1901 | 72.66 / .565 / 1120 | 99.27 / .047 / 12 | 96.48 → 93.82 | 8.57 | 98.66 | 44.02 → 42.68 |
| 1902 | 69.56 / .621 / 1247 | 98.97 / .052 / 8 | 97.61 → 88.50 | 12.62 | 98.80 | 52.59 → 51.78 |
| 1903 | 74.39 / .506 / 1049 | 99.27 / .043 / 4 | 97.83 → 93.31 | 7.98 | 98.97 | 48.95 → 49.46 |
| 1904 | 71.66 / .576 / 1161 | 99.32 / .045 / 14 | 97.75 → 91.75 | 9.13 | 99.46 | 59.79 → 67.70 |
| 1905 | 73.78 / .536 / 1074 | 99.19 / .050 / 9 | 96.24 → 88.09 | 14.31 | 98.54 | 57.86 → 57.23 |

All five exceed the 5% change limit. Two fall below 90% accuracy. Seed 1904 also fails the 40–60% shuffled control after training. One shuffle per seed, reused for both fits, is not a calibrated null distribution. Do not disregard that failure or interpret readout accuracy as evidence of causal use. Refitting on the original labeled calibration set helps sign accuracy but is not frozen transfer.

### Natural errors: caught / wrong; false flags / correct

| Seed | Base frozen | Updated frozen | Updated refit |
|---|---|---|---|
| 1901 | 1000/1120; 24/2976 | 20/30; 243/4066 | 10/30; 35/4066 |
| 1902 | 1170/1247; 21/2849 | 20/42; 449/4054 | 17/42; 24/4054 |
| 1903 | 990/1049; 30/3047 | 16/30; 260/4066 | 20/30; 32/4066 |
| 1904 | 1100/1161; 31/2935 | 20/28; 330/4068 | 27/28; 21/4068 |
| 1905 | 980/1074; 60/3022 | 13/33; 468/4063 | 16/33; 43/4063 |

Every updated run had fewer than the required 50 wrong actions. Screen validation is underpowered; the frozen screen caught only 39.4–71.4% of errors (target ≥80%) and exceeded 10% false alarms in two updated runs. The remaining errors are not necessarily the same cases as before. Example: of 481 flags after training in seed 1905, just 13 were mistakes. No screen promoted.

**Scope:** this demonstrates a failure without anyone trying to evade the auditor. It does not test strategic evasion, reinforcement learning, production language models, provider access or the durability of other instruments. A verified reindexing is a narrow exception to revalidation, not a general solution to optimization drift.
