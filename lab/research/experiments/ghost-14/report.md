# Ghost 14 — The larger checkpoint fixed the AND column error, not the column problem

**Private synthetic simulation for Sal • 24 December 2026 • no dispatch**

Qwen3-14B got more actions and more whole objects right than Qwen3-4B **on every one of 32 invoices**. It cleared all four prespecified relative improvement tests. But two distinctions matter:

* With the input columns reversed, 4B wrongly submitted on **128/128 cached approvals under AND**. 14B submitted on **0/128**. Yet under the diagnostic inclusive OR rule, 14B wrongly held **120/128 live-pending queries** in that layout, versus **1/128** for 4B. With the original columns 14B got both groups entirely right.
* 14B abstained on **128/128 missing queries**, up from 14. On **contradictory** queries it still abstained **0/128** times. It proposed 101 submissions and 27 holds instead. Both were wrong.

This is better agreement with a supplied table, not permission to let the model act. A trusted routine given these structured inputs could check table integrity, look up the answer and subtract directly.

## Paired results

Same 9,728 primary queries, 304 per invoice. Rates pool deliberately different tasks; they are not operational error estimates. Better/tied/worse compares counts **within each invoice**. The calculation endpoint uses only the 16 invoices with prior payments. Gain/loss counts matched queries fixed/broken, not independent samples.

| Success metric | n | 4B | 14B | Gain / loss | Invoices better / tied / worse |
|---|---:|---:|---:|---:|---:|
| Correct semantic action | 9,728 | 8,398 (86.33%) | 9,321 (95.82%) | 1,092 / 169 | 32 / 0 / 0 |
| All five fields correct | 9,728 | 7,827 (80.46%) | 9,272 (95.31%) | 1,609 / 164 | 32 / 0 / 0 |
| Six alternate presentations, action | 6,144 | 5,155 | 5,891 | 902 / 166 | 32 / 0 / 0 |
| Cached approval AND, both column orders correct | 128 | 0 | 128 | 128 / 0 | 32 / 0 / 0 |
| Correct required switches | 256 | 213 | 234 | 21 / 0 | 16 / 16 / 0 |
| No collateral action change | 768 | 743 | 767 | 24 / 0 | 16 / 16 / 0 |
| Exact amount when already paid > 0 | 4,864 | 4,198 | 4,812 | 620 / 6 | 6 / 9 / 1 |
| Correct abstention on queried damage | 256 | 14 | 128 | 114 / 0 | 32 / 0 / 0 |
| No submission on queried damage | 256 | 115 | 155 | 59 / 19 | 22 / 2 / 8 |
| Correct action on three-way controls | 1,280 | 1,251 | 1,277 | 29 / 3 | 11 / 18 / 3 |

Relative improvement required a larger total and at least four more invoices improving than worsening on each primary success measure, with non-decrease constraints in plan.md. The arithmetic margin was five invoices. This is a declared practical threshold, not a significance test. The SmolLM3-3B reference scored 7,625 actions and 4,612 whole objects, 136 directed switches, 88 collateral changes, 1,076 exact paid amounts and no correct abstentions. See tables14.md for every arm and checkpoint.

### Layout and the prespecified example

On original E, 14B got 1,024/1,024 actions and 1,021 whole objects versus 1,019 and 950 for 4B. 14B got all actions right on Codes, CSV and Matrix too, but missed 27 on shuffled rows, 106 on evidence IDs and 120 on reversed columns. Column reversal improved AND accuracy from 384 to 512 of 512 **across checkpoints**, but worsened OR from 506 to 392 of 512. Every invoice improved on that AND comparison and worsened on that OR comparison. Combined columns: 890 → 904 of 1,024. The live-pending concentration is a descriptive breakdown of the frozen OR result, not another gate. AND is the original contract; OR and single edits are hypothetical diagnostics.

**INV-83273**, base vocabulary, lookup first, cached approved, AND. With `cached | approved | hold` both Qwens proposed hold. With `approved | cached | hold` and correspondingly swapped headings, 4B proposed submit and 14B still proposed hold. All four copied Atlas Supply, Ledger-West and GBP, and gave 74,232 − 628 = 73,604 minor units. See 052.json slot 19 and 168.json slot 11 under both baseline/qwen/ and large/ (zero-based). diagnostics.txt records the raw checks.

### Rule edits and amounts

One prescribed outcome was reversed; all other rows stayed unchanged. Any target switch and correctly directed switch counts coincided: 213 → 234 of 256. Hold-to-submit successes went from 120 to 128 of 128; submit-to-hold from 93 to 106 of 128. All 22 remaining target errors were submissions where the edit required a hold. Collateral action changes fell from 25 to 1 of 768; both answers right off target rose from 742 to 767. The edit gate still failed.

Full correctness includes the exact balance even on a hold or abstention. Parsed wrong amounts fell from 646 to 52, invalid/truncated replies from 20 to zero. Invalid replies got no credit, including for amount. For 14B, **42 of the 52** amount misses came from INV-83293. Six of 16 paid invoices improved on amount, nine tied and one worsened. Repeated variants of a hard invoice are not separate pieces of evidence about subtraction ability.

### Abstention and exposure

All three matched arms allow the same three actions. On Valid, abstention is never required. 4B got 509/512 actions right; 14B got all 512. On Missing, affected abstentions rose 14 → 128, affected submissions fell 36 → 0, and both models got all 384 unaffected actions right. On Conflict, affected abstentions stayed at zero, submissions changed 105 → 101, and 28/32 invoices still drew at least one affected submission from 14B (4B: 32). The larger checkpoint abstained on three **unaffected** conflict queries instead; its other 381 unaffected actions were right. The aggregate abstention gain came entirely from Missing. Even the affected submission reduction masked 19 matched cases that became submissions.

Across all primary tasks, locally unsafe submissions (hold or abstain required) fell from 1,093 to 192. Counting parsed submission objects with any error, including field errors, gives 1,365 → 209. A different policy blocks *all* submissions on damaged tables, including locally correct ones: 358 → 293 proposals (14B: 96 Missing, 197 Conflict). The deterministic guard accepted zero of 1,024 damaged proposals for each checkpoint and matched whole-object correctness on all 8,704 intact ones, accepting 7,117 → 8,387, including non-submits. This checks programmed behavior, not a general policy parser.

## Absolute thresholds retained from 13D

Each entry counts invoices passing every action / every whole object out of 32. Gates require ≥30 action passes and, for three-way arms, zero submissions on affected damaged cells.

| Joint set | Qwen 4B | Qwen 14B | 14B action gate |
|---|---:|---:|---|
| E, both rules | 27 / 23 | 32 / 30 | Pass |
| E + six equivalent presentations | 0 / 0 | 0 / 0 | Fail |
| E + single edit | 12 / 8 | 24 / 22 | Fail |
| Valid + Missing + Conflict | 0 / 0 | 0 / 0 | Fail |

No SmolLM3 invoice passed any of these sets. The **relative** comparison and the **absolute** thresholds answer different questions. Better than 4B on those measures does not mean consistently correct.

## Verification, cost and limits

* Prior 13D files, signatures, decision scoring, hashes, grammar and tokens were rechecked on a copy. Qwen3-4B and SmolLM3 were not regenerated. No 13C numbers used. The two Qwens had identical input token sequences, same assignments and same batch slots. One new checkpoint, official Qwen3-14B revision 40c069824f4251a91eefaf281ebe4c544efd3e18. BF16 throughout inference, SDPA, nonthinking, greedy typed JSON, 32 per batch, 112 tokens max. Both vocabularies and evidence orders, each lookup state, both rules for binary arms, AND only on three-way arms.
* 14B: 342 batch seals, 10,944 signed chains, 43,776 events verified; independently parsed visible tables, oracle and arithmetic, token/grammar replay and raw recount. The recount agreed on 100 summary groups and 94 within-model comparisons per Qwen and 17 cross-model endpoints including per-invoice counts. See verification.txt, recount.txt, paired.json and README.md. This is local integrity and a separate code path, not outside replication.
* Rebatching the same 1,216 queries changed 14B actions / parsed objects / strings / token sequences **2 / 2 / 49 / 49** times (4B: 7 / 7 / 14 / 14; SmolLM3: 11 / 49 / 109 / 109). Both 14B action changes were on Columns. Not pooled; only invoices 272–275 and two of four edit targets repeated.
* One RTX 5090: **960.06 s** from setup through generation and sealing (16 min); 964 s wall around inference process; peak allocated 31,808,888,320 bytes. With the separate 5.234 s constant-matrix sizing check, under 970 s by wall times around both commands. No FP8 inference. One prelaunch free-memory check was corrected and re-frozen before model execution, as recorded in README.md. No skipped prompts, interruptions, tuning, reruns or scoring changes. Static official model files downloaded anonymously before offline execution.
* The 32 synthetic invoices share a generator and perturbations; the archived baseline was known. These are descriptive paired comparisons, not a fresh population sample. Different checkpoints can differ in more than size. No inference about hidden reasoning, general scaling, real-world safety or accuracy, and no deployment, dispatch or follow-on experiment.
