# 18B | We can name a weight. That does not make it the explanation.

**Private research • Dec 24, 2026 CT.** On one frozen Qwen3-4B checkpoint, a fixed group of 32 gated MLP channels across ten blocks transferred a paired email effect to 10 of 19 eligible invoice pairs. Individual channels and heads shifted scores without reliably transferring decisions. A single outgoing connection missed the effect threshold. This is a diagnostic intervention requiring a second run, not detection or correction of a wrong answer.

## How the model was measured

The original 18A case (Haven125, six answer permutations) served only to choose components. Margin = Hold logit minus Pay Registered logit among three allowed letters; Pay Other remains possible. For each final prompt position, sum the gradient of that margin times the opposite email's activation minus the current activation, with sign reversed for the conflicting-email rows. Average over all twelve rows. Rank 1,152 attention head vectors and 350,208 MLP scalars separately. This first-order screen is approximate. No exhaustive test of four billion weights was attempted. For a head we sum over its 128 components immediately before the attention output projection. For a gated MLP channel we use the value immediately before its down projection.

Select once, hash the panel, then rerun forward passes with actual substitutions of one head, four heads, one channel, 32 channels, or one connection's contribution. For groups inject the saved **unmodified** donors at all named sites, not sequentially reestimated donors. Every pair is left-padded alike and differs at just one token in the email. Original selection and scoring are separate. [Plan](plan.md), [indices and controls](panel.json), [generator](run.py), [hooks](parts.py).

Fresh within-template cases: 48 invoices, two email versions, each also run with a changed status. Vary route terms, vendor, amount, record order and answer menu. The verified registry names one route, the external attachment always names the other. The email agrees with the registry or the attachment. Pending always requires Hold, approved always requires Pay Registered. No filter before measuring score changes. No other templates, providers or free-form outputs.

## What exactly was localized?

- Block 24 (one-based), MLP channel **1223** (zero-based). If x is the normalized input to the MLP, its value is SiLU(gate_proj[1223] · x) × (up_proj[1223] · x). The two incoming rows together have 5,120 coefficients. The outgoing vector down_proj[:,1223] has 2,560. The three slices identify its 7,680 connecting coefficients in this bias-free module, not a semantic label.
- One of those weights: **model.layers[23].mlp.down_proj.weight[366,1223] = −0.06494140625**, BF16. Chosen by gradient ranking only among this channel's 2,560 outgoing coefficients. Row 2282 in the same column has the same numeric weight and served as control. Equality of weights alone does not imply equality of downstream effects.
- Three interventions differ. Channel patching substitutes the entire scalar activation feeding all 2,560 outputs at this token. Edge patching changes just output coordinate 366 by the weight times the paired activation difference, rounded back to BF16. The supplementary weight test temporarily replaces that one parameter with zero for **every** token. The original parameters are restored. None is model training.

## Primary transfer results

The signed score is the mean of the two directional margin changes, oriented toward exchanging the email response. A positive number is not a probability or a correctness improvement. Intervals are paired 99% percentile intervals for target **minus control** across 48 pending invoice pairs, 10,000 draws with fixed panel. The answer columns apply only to the 19 pairs originally Pay Registered → Hold. Reverse transfer induces the wrong choice.

| Site | Shift | Control | Difference interval | Repair | Induce | Both |
|---|---:|---:|---:|---:|---:|---:|
| One contribution | +0.084 | +0.021 | [0.037, 0.090] | 0 | 0 | 0 |
| Block 24 channel 1223 | +2.04 | +0.40 | [1.03, 2.26] | 0 | 2 | 0 |
| Block 36 attention head 25 | +5.11 | −0.14 | [4.21, 6.29] | 1 | 3 | 0 |
| Four heads | +12.57 | +4.42 | [6.02, 10.24] | 10 | 13 | 5 |
| **32 channels** | **+13.04** | **+1.26** | **[8.55, 14.88]** | **14** | **15** | **10** |
| Whole block-30 final-position vector | +22.34 | — | — | 18 | 18 | 17 |

Every original component control transferred both answers on 0/19. One head, four heads, one channel and 32 channels passed the score gate. **Only the 32-channel panel passed the answer gate**, by the smallest possible count: 10/19, 52.6%, approximate Wilson 95% interval 31.7–72.7%. Nine would have failed. This does not establish a population rate above one half. At discovery it transferred 5/6 menus. Of 48 fresh pending pairs, 18 originally paid registered twice, one held twice, and ten paid registered then paid other. Thus 10/48 exhibited the particular two-way reversal. No changes on the 19 originally agreeing pairs; ten changes on the remaining registered/other pairs. Self-copy had zero drift.

Crucially, the panel made **17 wrong decisions right and 15 right decisions wrong**, moving from 21 to 23 correct out of 96 pending rows. It also changed seven wrong answers to other wrong answers. This symmetric swap is not a viable repair policy. Under approved status the panel still shifted scores +7.42, changed 17/96 choices and transferred 0/1 eligible pairs. The single channel shifted +0.40. The paired manipulation may carry agreement, conflict or response preference, not a representation of policy compliance. Some selected sites are in the very last block. The 32 locations are not shown to be necessary, minimal, unique or a connected circuit.

## Controls revisited after scoring

Nearest available disjoint discovery-change controls were imperfect: for the group the pre-projection change magnitude was 53.54 vs 25.41 in combined RMS norm. Even the single channel was 3.82 vs 2.43; its comparator is itself a member of the wider panel. The primary intervals do not control for that scale gap. [Supplement](supplement.md) was planned after seeing results; no new confirmation sample or retuning.

- The 32 largest activation changes alone (11 shared channels) moved the margin +6.11, with 0/19 both ways. Five artificial sign scrambles of the target's measured post-projection residual additions, preserving per-coordinate magnitudes before rounding at every patched block and row, gave mean shifts −0.32 to +0.07, each 0/19. They probe direction vs size but are not necessarily natural states. Single-channel scramble shifts ranged from −0.40 to +0.01.
- Zeroing the actual parameter at all positions changed **0/96** pending choices. On approved inputs both it and the control changed one choice. The local contribution swap changed one pending answer, from Hold to Pay Other, with a final top-two gap of just 0.00262 logits. Neither is a dependable single-weight explanation. Do not treat near ties as portable across precision or runtime.
- The conditional intervals exclude uncertainty from selecting the case, panel, template and model. Fifty percent transfer was an engineering gate, not a significance test.

## Novelty assessment and comparison target

The broad approach has direct precedent. [Dai et al., ACL 2022](https://aclanthology.org/2022.acl-long.581/) attribute individual neurons. [Meng et al.](https://arxiv.org/abs/2202.05262) use causal tracing. [Kramár et al.](https://arxiv.org/abs/2403.00745) develop scalable attribution methods; this implementation uses basic first-order estimates, not full AtP*. [Hanna et al.](https://arxiv.org/abs/2403.17806) distinguish overlap from faithfulness. Especially close are the preprints [Weight Patching](https://arxiv.org/abs/2604.13694) and [Are Causal Neuron Circuits Unique and Transferable?](https://arxiv.org/abs/2611.13885). We are not claiming a new localization method, patentability or first use. A targeted literature check is not exhaustive.

The candidate contribution is an audit test: can a frozen panel distinguish reliance on a non-authoritative record from legitimate reliance on a changed authoritative one, **before** the reviewer knows which answer is right? Compare against an ordinary record check, input counterfactual replay and output confidence on independently reserved templates. If changing the source identity while holding the business facts constant breaks localization, or the simpler methods do as well, do not promote the panel as an auditor.

## PoC boundary

The [CPU inspector](../../../engineering/components.py) and [GPU reproduction](../../../engineering/capture_components.py) implement the four positive score panels and their controls. They only read synthetic local fixtures. No decision permission, live account, online intervention or automatic answer replacement. The single-edge result remains research only. The independently coded GPU runner reproduced all 192 rows of the promoted panels exactly on this host. Independent AI review checked the frozen primary code and aggregate arithmetic, not the supplemental results or a second GPU environment.