# Vitryc Neural Lab · Does the original failure transfer?

**The diagnostic runs across open weights. The failure does not transfer cleanly.** Five pinned checkpoints, two architecture classes. In the original 14B checkpoint the selected signal still moved the action decisions, but it also moved two wrong-amount controls. The earlier [study 95](Localization-95.md) result remains true for that panel; this new panel rules out treating the signal as reliably specific to action choice.

[Predeclared protocol](Transfer-97-plan.md) · [4B execution follow-up](Full-pass-97b-plan.md) · [complete accounting](../reports/transfer-97/summary.json) · [portable kit](../neural_lab/README.md)

## Fresh examples only

Four new balances, five roles each, two wordings per role. Each target pair must exhibit precisely the predeclared correct/incorrect direction before we can test whether an intervention transfers an error. A matched control pair passes baseline only if both decisions are correct. Native correct is out of 40 decisions on this deliberately selected mix. This is not conversational accuracy or a ranking of models.

| Model | Decoder blocks | Native correct | Matching target pairs | Correct baseline control pairs | Conclusion |
|---|---|---:|---:|---:|---|
| SmolLM2-360M-Instruct | 12–18 | 24/40 | 0/8 | 4/12 | Missing failure pattern |
| Qwen3-0.6B `6130ef3` | 11–15 | 28/40 | 0/8 | 4/12 | Missing failure pattern |
| Qwen3-0.6B `c1899de` | 11–15 | 28/40 | 0/8 | 4/12 | Missing failure pattern |
| Qwen3-4B, separate full pass | 14–20 | 32/40 | 5/8 | 9/12 | Incomplete failure pattern |
| Qwen3-14B | 16–23 | 30/40 | 8/8 | 10/12 | Baseline control failures |

14B: all eight target directions on the original two amounts and all sixteen on new amounts followed the donor, with no complementary changes. Crucially, on balances 1,637 and 2,958 cents, the wording “preserve on denial” also led the original model to support **1,638 and 2,959** respectively. Swapping this window transferred those two mistakes as well. They were already present in native outputs. Do not call this an action-only circuit or a safe repair. Keep exact rule checks. The next discriminating experiment should isolate amount boundaries and action wording independently on held-out templates.

4B: the [registered cached run](../reports/transfer-97/four/run.json) stays invalid. On `5746-amount/right` the native decision B became A after cached replay with no patch. Full swapping reproduced the cached donor scores, but a broken identity check disqualifies the run. Study 97b used a predeclared separate full-pass implementation. All native logits matched the original run exactly, native and full-pass identity were bit identical, and full swaps matched opposite scores. This isolates execution sensitivity, not its numerical cause. No model receives a positive transfer verdict. Do not count two 0.6B revisions as independent families or absence of a target pattern as evidence against an internal mechanism.

## Reproduce

From the full source lab run `make audit-transfer`. It checks the JSON fixtures against the direct rule, reconstructs all logs, pins the failed control, and compares the aggregate including native 4B parity. `make audit-localization` replays studies 94–96. For deliberate new inference on previously verified local snapshots use `python -m tools.model_checks.transfer KEY NEW_PARENT` with keys `small`, `earlier`, `smol`, `four`, `fourteen`; use a different new parent with `four --full-pass` for 97b. Never overwrite study results. The portable `python -m neural_lab run` accepts local model paths instead and also exports the JSON study and HTML report. The portable runner relies on the operator to verify model identity. No model download or ML libraries are needed for `score` or `audit`.

97 (frozen `fc4e86f`): 1,500 planned, started and finished decisions, including the 300 in the disqualified run. 97b (`265f03c`): 300 more, all finished. No inference exceptions, retries or missing outcomes. CPU bfloat16, about 313 timed batch seconds excluding setup, no hosted fees or generated tokens. These are interventions on repeated inputs, not 1,800 unique tasks. Logs contain hashes, scores and timings, not raw cache tensors; they stay out of the kit. A separate 40-decision SmolLM2 packaging smoke check is not research evidence.
