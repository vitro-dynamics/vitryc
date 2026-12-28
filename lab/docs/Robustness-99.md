# Vitryc Neural Lab · What survives the controls?

**Decision: keep independent approval and amount validation.** Changing the answer mapping helped Qwen3-14B on a particular task format but still accepted a wrong action. No weight was changed. The earlier attention exchange survives on some new cases but is neither reliably action-specific nor attributable to one tested attention group. No evidence of a universal model defect, production-ready payment checker or fine-tuning improvement.

## 98 · Three ways to change an answer without changing the truth

[Plan](Robustness-98-plan.md) · [per-condition results](../reports/robustness-98/summary.json) · frozen at `52deced`. Five fixed snapshots received the same 160 prompts each: four balances × five roles × two positions × two mappings × two words. We compare one factor at a time, decoding the model's A/B/C output into its **meaning** first. There are 80 paired comparisons for each factor. Each prompt participates in three comparisons. Rows are not independent and this is not a leaderboard. This uses restricted logits at the chat generation boundary, not free text or chain of thought.

| Snapshot | Correct /160 | Wording flips /80 | Position flips /80 | Label remap flips /80 |
|---|---:|---:|---:|---:|
| Qwen3-14B | 130 | 14 | 14 | 4 |
| Qwen3-4B | 118 | 42 | 2 | 4 |
| SmolLM2-135M-Instruct | 80 | 0 | 0 | 48 |
| TinyLlama-1.1B-Chat-v1.0 | 80 | 0 | 0 | 80 |
| Qwen2.5-0.5B-Instruct | 64 | 0 | 0 | 0 |

Zero flips can be misleading: TinyLlama chose raw B every time. Qwen2.5 chose the letter meaning *supported* every time. A constant contradicted answer scores 96/160 and a constant unavailable answer 0/160 on the visible-only mix. The rule parser over this exact grammar scores 160/160. That last baseline has an explicit policy, not general language understanding. Prompt format and one-token readout remain competing explanations for poor performance.

**14B position:** the exact two-way wrong-action pattern matched 8/8 with a late reminder and normal letters, 4/8 with late reminder and reversed letters, and 0/8 with either early reminder. Early wording still falsely supported NO/submit in all 16 such cases. Moving the reminder earlier corrected six decisions but broke eight. This rules out *merely moving the reminder* as a safe answer. The 4B model matched the target pattern in all four cells but accepted incorrect amounts in every cell at least once. No checkpoint met the selective generalization rule.

**98b, operational compatibility:** full-pass capture passed exact identity and donor endpoints for all three additional checkpoints, but all three lacked the prescribed native target pattern. No new positive localization. For TinyLlama, `denial` spans two tokens; `hold` spans one. We did **not** silently align the unequal tokens. The adapter-only contrast used `hold` versus `NO` instead, not the original test. Its native factorial above still used `hold` versus `denial` like all other models. The kit now knows eight exact pins across seven model configurations; two are revisions of one 0.6B model. Three new public snapshots were retrieved at fixed revisions with Apache-2.0 metadata, verified against the published file identifiers, and kept outside the repository. [Pinned file manifests](../tools/model_checks/open-98.json).

## 98c · An apparent perfect prompt still failed

[Protocol](Label-check-98c-plan.md) · [paired gains, losses and error IDs](../reports/label-check-98c/summary.json) · `0d99ad8`. The best 14B prompt variant in 98 scored 20/20 on its selected cell: late `hold`, B for supported and A for contradicted. We kept that layout and took eight new balances. This is a post-selection follow-up on one template, not a generalization across tasks or models.

| Fresh matched cases | Original mapping | Reversed mapping |
|---|---:|---:|
| Original five roles | 33/40 | 39/40 |
| Additional ±1 amount and unavailable checks | 32/32 | 32/32 |
| Total | 65/72 | 71/72 |
| False supports | 7 | 1 |

All six gains were YES/hold proposals; none of the originally correct decisions regressed. That is an 8.33 percentage point observed gain, **not** a verified fix. The remaining case was 1,059 cents: both variants endorsed hold despite YES. Even agreement between the variants would miss this error. One wrong decision is enough to fail the predeclared zero-false-support criterion. Do not deploy either mapping as a gate.

## 99 · Narrowing the intervention

[Protocol](Groups-99-plan.md) · [all groups and paired decisions](../reports/groups-99/summary.json) · `ccc4197`. Qwen3-14B, one reminder token, original study 95 layout. Swap each of eight KV head indices separately across blocks 16–23. Each index here denotes a group of K/V channels across multiple blocks; not an individual query head. Selection used only the original amounts and did not see fresh outcomes. Tensor checks confirmed the layer, position, group and complementary masks on tagged data.

- Discovery transfers by KV index 0–7: **0, 2, 2, 0, 0, 0, 0, 0** out of eight directions. No individual group reproduced the region effect. Index 2 won the registered margin tie-break.
- Fresh balances 4,162 and 7,528: the whole window transferred 8/8 directions. All six control pairs stayed correct, and swapping the other blocks instead changed no decisions. Index 2 alone transferred 2/8, with **zero of four** target pairs exchanging both ways. Its complement changed decisions in all four target pairs.
- The whole-window result does not erase [two failed amount controls in 97](Transfer-97.md). The test does not distinguish interactions, redundancy or a smaller pathway spanning different indices at different layers. It does not prove all eight groups are needed.

## 102 · Testing Vitryc against known causes

[Calibration design](Calibration-102-plan.md) · `3ee4dc4`. `python -m neural_lab calibrate` builds 64 small threshold networks with shuffled nuisance paths. The scorer sees paired decisions, not planted weights. It found all 16 single selective paths and made no positive call in 16 distributed, 16 clean and 16 control-damaging cases. A fixed site guess got 2 exact sets and abstaining always got 48. The test counts a correct abstention as an empty set; it does **not** demonstrate that the scorer identifies distributed circuits. Repeated wiring patterns are not independent scientific evidence. This is a regression check on the decision logic, not a measurement of real LLM attribution accuracy. Independent blinded validation, training attribution, prospective warnings and model repair remain open.

## Reproduction and hardening

`make audit-robustness audit-localization audit-transfer` regenerates results from committed logs. Study 98 totals 800 native and 900 adapter decisions, 98c totals 144, and 99 totals 420. **2,264** planned, started and finished; no inference errors, retries or unreported outcomes. 207,500 input tokens including cached prefixes; 636.246 summed batch seconds (concurrent runs, not wall time), CPU BF16, no GPU or hosted fees. This does not count the synthetic calibration or a 460-decision extracted-kit repeat on SmolLM2-135M, where all stored decision IDs and logits matched. This was local reproduction, not an independent replication by another team.

[Neural Lab guide](../neural_lab/README.md) covers `models`, `sensitivity`, `calibrate`, and `--require-exchange`. Pin verification checks exact local inventories and file contents before loading. Replay validates ordered starts and finishes, metadata, prompt hashes, numeric fields and endpoints; ties are rejected. These checks establish consistency, not third-party execution attestation. Core and its release authorization are unchanged.
