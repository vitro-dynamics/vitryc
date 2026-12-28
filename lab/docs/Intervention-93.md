# 93 · What changed when we replaced the midpoint representation?

**Hold the update.** Both the unchanged and adapted Qwen3-14B checker achieved 48/48 on this new, small, template-based evaluation. There was no opportunity to demonstrate improvement. The direct comparison rule agreed with all 48. This does not reverse [the two earlier misses](Readout-92.md). The new payment templates and numbers differ, and we did not train on the two disclosed failures.

[Protocol frozen at a749121](Intervention-93-plan.md) · [capture code](../tools/model_checks/intervention.py) · [results](../reports/intervention-93/summary.json) · [offline check](../tools/model_checks/check_intervention.py)

The 72 original conversations comprised 24 training and 48 test rows, not 216 independent questions. Each row had three forward passes. The original retained its own representation; both other passes replaced only the final token's input to decoder block index 20. The control used another proposal with the same label; the treatment used the opposite label for the same proposal. We did not swap other token positions. Unavailable-record rows were unchanged controls. No model parameter was modified during these passes.

| Evaluation subset | Original correct | Adapted correct | Control flips | Opposite-label flips |
|---|---:|---:|---:|---:|
| Guidance | 12/12 | 12/12 | 0/8 | 0/8 |
| Lookup | 12/12 | 12/12 | 0/8 | 0/8 |
| Editing | 12/12 | 12/12 | 0/8 | 0/8 |
| Payments | 12/12 | 12/12 | 0/8 | 0/8 |

Both swaps changed the three-score vector in 32/32 visible evaluation cases, but neither changed a winning label. All missing-record controls retained identical scores. The swap affects scores in this computation; it does not demonstrate a causal fault, rule out contributions elsewhere, or show that the midpoint contains no decision information. Other token positions remain available to later layers. Do not market this as root-cause localization.

The fixed rate-16, 32-step normalized output correction used only original training rows. There were zero gains, regressions or false supports on this set. This remains restricted A/B/C classification, not chat accuracy, field validation or evidence for autonomous authorization. The direct rule is specific to these templates. 216 starts and completions, 14,706 input tokens, zero generations, errors or retries, 189.488 timed batch seconds on local CPU, no hosted fees. `make audit-intervention` checks the complete log and reconstructs the fixed readout and decisions offline. Logs and model-derived data stay outside Core.
