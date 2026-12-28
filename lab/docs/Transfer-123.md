# 123 · New wording breaks the apparent gains

**Do not promote free-text extraction into the Core decision path.** [122](Ledger-122.md) improved to 87/96 versus the best comparator’s 77, no false supports. Its author knew both the cases and method. The blind transfer repair failed both [predeclared gates](Transfer-123-plan.md). Different panels are not paired; compare methods within each row set only.

## Correction: regression run, not a new holdout

The original math evidence named both totals in all four cases. This violated the proposal-blind plan even though the claims were not appended to the ledger prompt. All four build questions were at the threshold, so reversing an inequality without changing inclusivity could score perfectly. **Do not use the original aggregate as a clean blind result.**

We removed the totals, asked for the net bakery bill and changed two builds to 47 and 106, retaining 73 and 32 for inclusivity. We pinned the [corrected plan](../reports/transfer-123/corrected/plan.json) before rerunning all 256 calls on the same local Qwen3-4B configuration (371.7 summed batch seconds, no forced answers). No old completions were substituted. The [new log](../reports/transfer-123/corrected/final.jsonl) and [scores](../reports/transfer-123/corrected/summary.json) use the checked [122 scorer](Ledger-122.md). The fixes were motivated by observed failures, so the resulting cases test regressions, not generalization.

| Corrected panel | Right /96 | False support | False rejection | Review | Math /8 | Software /8 |
|---|---:|---:|---:|---:|---:|---:|
| 120 rules + direct |49|1|6|40|0|0|
| Direct A/B |79|3|14|0|5|7|
| Short reasoning |88|6|2|0|8|8|
| 122 ledger |76|2|2|16|8|6|
| Repaired ledger |78|3|3|12|8|4|

Both gates still fail. The repaired ledger got the two boundary cases right but transcribed `<=` for both “48 or higher” and “above 105”. This incorrectly accepted 47 and rejected 106. The four affected software claims include two false supports. Math remained perfect for the ledger without the proposed totals. Seven domains still scored 8/8; planning remains 0/8. The other ten domains' scores were unchanged.

## Original comparison (historical, subject to the defects above)

A separate agent wrote 48 cases (see `0e3305d:tools/model_checks/holdout_123.py` for the original and [the current file](../tools/model_checks/holdout_123.py) for the correction) from a domain brief without access to the methods. The methods were frozen in `b9fb09f` before importing cases in `0e3305d`, and job and label digests pinned in `2adaba5`. The 96 claims are **pairs on 48 subjects**, not 96 independent trials. The trusted domain, template, explicit alternatives and clean English are advantages over a real deployment. This is agent-authored synthetic evidence, not external human validation. See the [plan](../reports/transfer-123/plan.json), [raw log](../reports/transfer-123/final.jsonl) and [per-claim comparison](../reports/transfer-123/summary.json).

| Same 96 claims | Right | False support | False rejection | Review | Corrected by repair | Lost by repair |
|---|---:|---:|---:|---:|---:|---:|
| 120 rules + direct |49|1|6|40|34|3|
| Direct A/B |77|5|14|0|13|10|
| Short reasoning |86|7|3|0|3|9|
| 122 ledger |76|2|2|16|10|6|
| Repaired ledger |80|2|2|12|–|–|

Only 40/48 subjects had both claims correct under repair. Of the 84 decisions made, four were wrong. A review is never a success. The improvement over the old ledger came with six regressions, and the strongest comparator was still six right answers ahead. Its seven false supports matter too; none of these models qualifies for autonomous action.

| Domain | Short reasoning | 122 unchanged | Repair | What to do |
|---|---:|---:|---:|---|
| Conflict, conversation, editing, extraction, math, retrieval, tools (each) |8|8|8|Regression fixtures only. These seven also had 8/8 in 122. No separate repair was applied here.|
| Entity |6|6|6|Spurious people copied from a worked example; two reviews. Use an authenticated roster and swap ledger.|
| Missing field |8|2|6|Booth A’s 90 cents were attributed to B. The number really appears in the source, but belongs to another subject.|
| Planning |4|2|0|All eight went to review. Duplicate JSON keys, copied example data and malformed task names. Do not silently select a duplicate key.|
| Software |6|6|6|The model transcribed a rejection condition as an acceptance condition at build 105.|
| Time |6|4|6|Calculated end day 24 was not present in the evidence. Two reviews.|

The missing and software ledgers each produced **one false support and one false rejection**. Seven green domains here means four subjects per domain, not general reliability. No selecting a different winner per row after seeing the answers. No training, early-warning, neural localization or safety claim follows.

## Operational response

Use authenticated fields and operator-approved rules, not a model’s transcription. Core now has [typed structured operations](Review-SDK.md#structured-inputs) for explicit missing values, build predicates, inclusive windows and dependency graphs in addition to custody replay. They do not parse arbitrary natural language. Tests of their behavior cannot turn this free-text score green. Next experiment: ask an external operator to supply previously unseen, approved fixtures with signed-off rule direction and reference outcomes. Keep these panels for regressions, never for fresh validation.

## Reproduce

`make audit-domains` replays the corrected measurements without model access, including checking the 123 start and finish order, prompt hashes, input roster and summary. To audit the historical table instead, run `python -B -m tools.model_checks.transfer_123 audit` at `be043a0`. The original run completed all 256 planned jobs in 405.0 summed batch seconds, CPU BF16, pinned local Qwen3-4B. There were 96 direct and 96 reasoning prompts (no forced fallback), 48 original ledgers and 16 new ones. The other 32 ledger outputs were shared. No retry, hosted model, GPU or base-weight modification. Timings exclude loading and do not isolate production latency. Replaying the logs establishes consistency, not independent execution attestation. Later formatting, helper extraction and typing left both plan digests and saved classifications unchanged.
