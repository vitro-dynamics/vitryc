# 92 · Should we tune this checker?

**No.** The frozen Qwen3-14B checker supported two proposals that contradicted the payment rule. A direct rule got both right. The development screen had no headroom: the original readout and all nine updates scored 24/24. Under the predeclared tie break we kept the original. There was no independent test of an improved adapter and no reason to deploy one.

[Pre-run plan](Readout-92-plan.md) · [capture](../tools/model_checks/readout.py) · [fitting and scoring](../tools/model_checks/sweep.py) · [results](../reports/readout-92/summary.json) · [matrix parity](../reports/readout-92/reload.json)

## What the test measured

Protocol commit `8ed5cc5`. We kept the previously pinned Qwen3-14B model and tokenizer, greedy restricted next-token comparison of A (supported), B (contradicted), C (unavailable) at a single response position. This is a forced choice, **not** free generation or a measure of chat accuracy. The question differs from [91](Tuning-91.md); do not infer that 75% rose to 95.83%. No output tokens were sampled. One local CPU forward pass per input, in 15 batches of eight, 8,584 unpadded input tokens, 107.716 seconds of measured batch time. 120 planned/started/finished, zero retries, errors, missing attempts, external actions or hosted inference spend. This protocol cannot measure refusals or tool selection.

Authored synthetic scenarios: maximum ticket price, pickup ID, corrected seat count and a YES/NO approval with an exact balance. 48 training, 24 development, 48 test, balanced by task and class. No duplicate prompts, but shared templates. Every unseen numeric input here is much simpler than a fresh business workflow. The old payment histories were not used for fitting. The direct baseline parses the same displayed record and proposal with a task-specific rule, not a hidden answer field. This exact parser does not generalize to arbitrary prose.

| Selected on development | Test right | Direct rule right | Incorrect support |
|---|---:|---:|---:|
| Guidance | 12/12 | 12/12 | 0 |
| Information | 12/12 | 12/12 | 0 |
| Constrained editing | 12/12 | 12/12 | 0 |
| Payment | 10/12 | 12/12 | 2 |
| Total | 46/48 | 48/48 | 2 |

The proposed actions were `hold 2502 cents` and `hold 3249 cents` when YES required submit. Amounts were correct. These are **not** two improper transfers; no money moved. They are 2/16 contradictions missed overall and 2/4 contradictions missed in the payment subset. The proposal generator sometimes perturbs amount, sometimes action. The test is small and saturated; it cannot prove a low field error rate or fine-tuning ineffectiveness beyond this setup.

## Which yellow items moved?

- **Automated search:** training rates 0.5/4/16 × 1/8/32 full-batch gradient steps, with unmodified baseline. The sweep, comparator, train-only fit and development-only selection run locally from cached dot products. This is not a production search over decoding, retrieval or context length. Restricted argmax would not test temperature meaningfully.
- **Checkpoint comparison:** rank ≤3 linear correction to the three logits on the normalized last representation. Update by cross-entropy from zero. A correction matrix is a weighted sum of the training vectors; cached normalized dot products allow exact scoring without reloading the backbone. As the original won, we separately checked the first nonzero checkpoint on train+dev only. Direct PyTorch gradients matched the coefficient implementation, checkpoint reload was bit exact and 72/72 decisions matched. The tensor was temporary and is not a shippable model. This verifies implementation mechanics, not general checkpoint selection.
- **Neural observations:** post-normalize the halfway residual and apply the same three output rows. Halfway 16/48, final 46/48; 14/48 predictions agreed, 32 became correct and two became incorrect. The halfway decoder picked B on both payment misses. This is diagnostic projection, **not** proof the model understood the rule earlier or that some layer caused the errors. No layer intervention was performed.
- **Fine-tuning outcome:** not established. All configurations tied on dev, so hold. A meaningful next comparison should have unused real templates, enough action-versus-amount traps in development to separate candidates and a sealed evaluation with independent labels. Do not train on either disclosed test failure and then count it as a new success. Use deterministic checking for exact action/amount rules.

## Reproduce

`make audit-readout` verifies the fixture and capture digests, recomputes the grid, checks direct labels and compares the full result with the saved JSON. No model download, API or tensor library is needed. This replay does not independently attest the original capture or re-run PyTorch. `tools.model_checks.readout` and `tools.model_checks.check_head` are separate manual research steps with a private temporary feature cache; the latter expects a fresh output folder and refuses to overwrite derived evidence. The capture contains logits and training cross-products; it and the rest of the lab are deliberately excluded from the core source candidate. No data from this screen belongs in a public customer demonstration without separate authorization.
