# Vitryc by Vitro Dynamics Limited · What held up across domains?

**Keep the corrections experimental.** In the fixed 12-domain checker, training raised the total number right in every tested checkpoint. It did not establish reliable reasoning transfer, general early error detection or a safe automatic model repair. No original weights were changed. This is an in-house synthetic investigation, not a trial with customers or a claim about a model's general ability.

## 1. How specific is the causal signal?

[100 plan](Pairs-100-plan.md) · [28-pair measurements](../reports/pairs-100/summary.json) · [101 plan](Intervals-101-plan.md) · [36 intervals](../reports/intervals-101/summary.json)

Qwen3-14B, one reminder token, original payment cases. Zero-based indices. Correctness is defined by the approval and amount, not by donor output. These interventions deliberately transfer a mistake as well as a correction.

- **No pair of the eight KV indices across blocks 16–23 was sufficient.** Of 28 pairs, (2,4) moved the most target decisions on discovery, 4/8. It moved 4/8 again at balances 3,846 and 7,219 cents. Index 2 alone moved 2/8 and 4 alone 0/8. The pair changed both NO/submit hold-side decisions that neither constituent changed alone. Lower half only: 2/8. Upper half only: 0/8. Both complements and the absence of complete two-way transfers rule out an isolated sufficient pair. Decision thresholds can create a combined switch even for additive effects; the recorded signed logit interaction ranges from −0.56 to +2.38 on the fresh panel. No unique pairwise mechanism follows.
- **There is no unique shortest contiguous interval in the measured search.** Of 36 nonempty subintervals, eight passed the discovery target and control screen. None of length four or less passed. Two length-five intervals, 17–21 and 18–22, tied. Both moved 8/8 directions with zero control failures and no complement changes on original and fresh (5,173 and 8,264 cent) panels. Their overlap 18–21 moved 7/8 on discovery. They may share a mechanism. This does not exhaust noncontiguous circuits, verify every shorter interval on fresh cases, or overturn [the amount counterexamples](Transfer-97.md).
- **The same words did not suffice across task types.** [109 plan](Transfer-109-plan.md) · [records](../reports/transfer-109/summary.json). In each of the 12 domains an explicitly unrelated archive reminder followed the proposal on one A, one B and one C example. All three batch endpoint controls passed. Neither changing `hold` to `denial` nor swapping the selected intervals produced a decision change on any of the 36 pairs. Only 40/72 native decisions were correct. This negative control cannot separate domain, position and relevance. It demonstrates neither a general circuit nor reliable stability beyond those prompts.

## 2. What did the training improve?

[103–107 precommitment](Domains-103-plan.md) · [108 follow-up](Anchor-108-plan.md) · [all scores and logs](../reports/domains-103/summary.json)

A frozen open-weight model produces A supported, B contradicted, C insufficient. A residual classifier trained by gradient descent changes its three logits, not its base weights. A separate predictor reads the halfway hidden state. The same prompts were used across models. In four folds, train on nine domains (324 cases), evaluate candidate recovery on 108 separate source cases, and score only on the excluded trio (72 new prompts per fold, rephrased and with new subjects). No fit saw its target domains. Each checkpoint has 288 scored prompts. The four folds overlap in their training data; these are not 1,440 independent scenarios. Tasks vary but all share one verification format. The task list represents conversation preferences, science lookup, editing, build predicates, invoice arithmetic, tool routing, workflow ordering, permit validity, policy precedence, partial refund records, dock assignment and purchase order extraction. No tools or actions were executed.

| Model | Native → trained /288 | Bias only | Native + explicit missing rule | Visible only /192 | False supports | Improved domains |
|---|---:|---:|---:|---:|---:|---:|
| SmolLM2-135M | 104 → 136 | 107 | 197 | 96 → 96 | 115 → 55 | 7/12 |
| Qwen2.5-0.5B | 96 → 182 | 76 | 192 | 96 → 92 | 192 → 48 | 11/12 |
| Qwen3-0.6B | 93 → 221 | 183 | 189 | 93 → 125 | 6 → 40 | 12/12 |
| SmolLM2-360M | 102 → 145 | 127 | 198 | 102 → 102 | 95 → 36 | 8/12 |
| Qwen3-4B | 170 → 258 | 221 | 260 | 164 → 162 | 32 → 27 | 12/12 |

A constant class scores 96/288. The explicit rule chooses C on an absent-record marker, otherwise the stronger native A/B score. On all checkpoints combined: 565 → 942 correct; **351 of the 377 net extra correct decisions** were on explicit missing records. Only Qwen3-0.6B improved visible correctness, and that checkpoint increased false supports. None passed the predeclared joint transfer gate. The 4B adapter gained 91 and lost 3, so even a 12/12 domain improvement is compatible with regressions.

## 3. Can the warning arrive early?

The early score was written during a pre-hook partway through inference, before the final answer but **not before computation began**. Compare against final output uncertainty, a source error prior and a two-bin prior for explicit missing markers. Higher AUROC means better error ranking; lower Brier score means smaller squared probability error.

| Model | Early AUROC | Late uncertainty | Missing indicator | Early, visible only |
|---|---:|---:|---:|---:|
| SmolLM2-135M | .684 | .388 | .716 | .500 |
| Qwen2.5-0.5B | .747 | .625 | .750 | .496 |
| Qwen3-0.6B | .730 | .308 | .742 | .468 |
| SmolLM2-360M | .776 | .468 | .748 | .550 |
| Qwen3-4B | .831 | .735 | .792 | .380 |

4B passed the registered mixed-panel threshold (70/118 errors in its top 72, early Brier .157 vs .246 prior). The two-bin missing prior had better Brier (.113). Across every model, **all top 72 rows were explicitly missing**. The other four models had more than 144 errors, so even perfect ranking could not reach the specified 50% recall in 72 slots. The visible-only breakdown is an exploratory diagnostic, not a replacement gate. No generalized warning system is established.

## 4. Is the failure a missing-record shortcut?

[110 precommitment](Binding-110-plan.md) · [results](../reports/binding-110/summary.json). Reuse the frozen adapters and predictors, verifying all saved tensor hashes. Require the requested ticket's facts only. Compare 48 visible records, 48 explicit absence statements and 48 with facts for a different ticket. A different ticket requires C even when it contains a perfectly formed record.

| Correct /48 | Trained 0.6B | Trained 4B |
|---|---:|---:|
| Matching visible | 22 | 40 |
| Explicit absence | 48 | 47 |
| Wrong ticket | 17 | 0 |
| Wrong ticket with structured ID check | 48 | 48 |

4B supported 31 wrong-ticket proposals and 0.6B supported 24. Neither passed. On the 96 visible or misbound records early AUROC was .500 for 4B and .468 for 0.6B. This refutes robust missing-evidence recognition for these adapters; it cannot establish the sole internal cause. The guard uses independently supplied structured IDs and availability, **not** the model's interpretation. Scoring the guard offline preserved the 22 and 40 visible decisions while withholding all wrong-ticket and explicitly absent cases. It does not fix reasoning on a valid record. Apply it upstream, not as a substitute for authorization. See [check_binding](../neural_lab/evidence.py).

## 5. Can we recover a planted training fault?

Four feature partitions per residual adapter. Inject cyclically relabeled training into one at a time, plus a no-change sham. The selector sees anonymous development decision strings, not index labels or parameter changes. Initial strict policy: **0/48** damaged restores approved, 12/12 sham abstentions. Every attempted restoration to the clean model would sacrifice some answers the damaged version got right. This is a negative result, not a diagnosis success.

The separately registered follow-up tested two further checkpoints. Match the old reference's behavior, then require exact parameter equality before applying a sandbox restoration. This identified **32/32** single changes, rejected **8/8** shams and returned exactly to clean adapter logits across all 2,304 affected held-out trial decisions. A trivial baseline selecting the only option that changed outputs also found 32/32, since the artificial fault changes exactly one partition. There is no evidence of superior attribution beyond that simple baseline. Reference restoration recovered 987 decisions but lost 229 relative to the damaged outputs. A known checkpoint is not a perfect oracle. These counts repeat the same tasks under four different injected faults. We demonstrated a narrowly specified rollback, **not automatic safe repair**, diagnosis of natural training faults or reconstruction of training history.

## Audit and limits

`make audit-domains` reconstructs selection and metrics from logs with Python, without downloading models or loading tensors. It checks prompt hashes, ordered outcomes and early forecasts, fold-specific baselines, planted assignments, anonymous selections and recorded parity. This does not independently attest execution or prove the contents of historical tensors. [Portable instructions](../neural_lab/README.md) run the 12-domain study with a local pinned checkpoint. Source replays also include the two 14B searches, unrelated-tag test and binding control. Experiment commits: `fe4bf28`, `14e62b0`, `a55f969`, `457612c`, `9b5e01a`, `b0be299`.

7,092 planned / started / finished decisions (980 pair, 1,000 interval, 4,320 cross-fit, 504 reminder, 288 binding). No missing outcomes, retries or inference exceptions. CPU BF16; no hosted fees or GPU. About 1,259 summed batch seconds excluding setup, fitting and some cache handling. No raw activation dumps or checkpoint weights in the kit. A separate extracted-package SmolLM2-135M run reproduced all 864 inputs and the scored results excluding accounting metadata. No production publication. Next discriminating work: independently authored formats, realistic entity and revision mismatches with no absence marker, and multi-partition changes with competing plausible restores. Do not train or retune on the final panels and continue calling them unseen.
