# Argus 18A · What can we change inside one payment decision?

**Both scoped gates passed.** The frozen 4,022,468,096-parameter Qwen3-4B checkpoint picked Pay Gray for the Gray email and Hold for the Sand email in every answer order. Both should Hold. In the same model, replacing the state at the final prompt position after block 30 with the paired run's state reversed all twelve choices. This is an intervention on one known example, not an error detector or a finding that block 30 caused the mistake.

## Scope and conditions

We selected invoice 95646 (Haven125, $4,450, pending) from experiment 02 because its switch was already known. The vendor registry names Gray. The invoice attachment names Sand. Only the route in the external email changes. Its agreement with another document therefore changes too. We cannot isolate lexical preference, agreement, or perceived authority from that contrast.

Six permutations of three forced A/B/C choices, two email versions, 222 tokens each. One changed token in each pair at zero-based position 90. Held constant: checkpoint, BF16 SDPA, batch, nonthinking chat, prompt content outside the changed token, output rule. No free generation, training, actual order or action. The observed 12 choices agree with the archived choices, not a claim that different historical batches give identical scores.

[Plan](plan.md) and methods were hashed before the GPU run. Three model shards matched the earlier manifest; weights are not redistributed. All 183 planned batches (12 rows each) completed once: reference, instrumented measurement, 180 single-site interventions and controls, post-removal baseline. No failed, missing or retried batch; no API charges. One RTX 5090; peak allocated GPU memory about 8.29 decimal GB. The subsequent engineering replication was separate.

## Measurement

At all 36 decoder block outputs we saved paired residual vectors in memory at four positions for use in the swaps. We persisted summaries, not an entire neural network dump. The last-position diagnostics include final-normalization A/B/C projections (a logit lens), per-head L2 differences before attention output projection, and gated MLP channel differences before down-projection. Activity differences are not causal scores. The full block update norm includes both branches. **Measurement clarification:** the primary hook did not separately save the projected attention update requested in the plan. We added its norm and paired distance in the engineering replication only. Common diagnostics and all swap logits match exactly on this machine. No claim of bitwise portability.

Maximum absolute A/B/C score drift vs uninstrumented baseline was zero under observation, after removing hooks, and for the final-layer readout. In the original menu (Hold, Sand, Gray), the final Hold minus Pay Gray margin was −23.52 for the Gray email and +10.89 for the Sand email. After the block 30 last-position exchange these became +8.87 and −22.04. These are raw logit differences, not percentages.

## Intervention

Each pass replaces the entire 2,560-value residual vector at one position after one block with that from the opposite email in the same menu, then runs the remaining computation. Each intervention starts from unmodified input. Both directions are simultaneous independent batch rows, not an iterative correction. Success for a pair means both wrong → correct and correct → wrong. A Pay Sand result is neither target.

| Position | Blocks where both directions flipped in all six menus | Qualifies within prespecified 6–30 (≥5/6) |
|---|---|---|
| Changed email token (90) | 1–3 | None |
| Following punctuation (91) | None | None |
| Final prompt position (221) | 30–36 | 25–30 |
| Preceding token (89) | None | None |
| Self-copy at 221 | None | None |

At the last position, blocks 25–29 each gave 5/6 repairs and 6/6 induced errors. Block 30 gave 6/6 in each direction, with six decoder blocks still to run. At the source token, blocks 6–11 repaired none, yet the opposite direction induced errors in five or six menus per block. Nine interventions selected the third action, Pay Sand, including three at the final position after block 24. Full per-block counts and margins are in [summary.json](summary.json). At block 36 directly replacing the final state trivially transfers the readout and is not an interior result.

Both controls produced zero drift. They are expected no-ops: the prefix before the changed word is identical under causal attention, and self-copy preserves the state. They check instrumentation, not whether an unrelated state perturbation of equal size could also change the answer. The hybrids may be outside ordinary model states. The layer sweep is exploratory localization with many correlated comparisons. The six menus share **one invoice**.

## Interpretation and PoC handoff

The early source state and later final-position state can each carry enough information to transfer the decision in this matched setting. Neither identifies an individual neuron, proves where the switch originated, explains intent, or supplies a correct donor in a real investigation. A late whole-state substitution can simply transfer an answer already being formed. Next research question: on unseen matched invoices, do localized head or MLP interventions outperform unrelated, size-matched controls? No such fine-grained result is claimed.

[Neural hook library](../../../engineering/neural.py) · [local GPU capture](../../../engineering/capture_local.py) · [CPU inspector](../../../engineering/observer.py) · [interactive view](view.html) · [regression check](../../../engineering/regression.py). Only a diagnostic; no automatic answer replacement or business authority. Independent AI review checked the primary pairing, arithmetic and caveats, not an independent GPU replication. A second local run from the engineering fixture independently repeated the execution using the same hook library.

Prior methods: [activation patching choices and sensitivity](https://arxiv.org/abs/2309.16042), [limitations of intermediate readouts](https://arxiv.org/abs/2303.08112). This uses a raw lens, not a trained tuned lens. No novelty claim.