# 122 · Typed ledger results

**Scoring correction.** Replaying the same 240 saved calls with stricter ledger checks and template-aware comparison yields [88/96, nine perfect domains](../reports/ledger-122/final-rescored.json). Only `final/missing/2/0` changed: “384 cents” matches a template that already says cents. The ledger now has two false rejections, no false supports and six reviews; agreement with direct answers gives 55 correct, two errors and 39 reviews. Neither gate changes. This is a post-hoc rescore, not a new test. The original analysis follows.

**The ledger beat every baseline on new cases, 87/96 against 77/96 for the best one, with no false supports. It is not all green: 8 of 12 domains were perfect.** Three true claims were wrongly rejected and six went to review.

[Plan](Ledger-122-plan.md), frozen in `604ee2a` · cases frozen in `a96de7f` · [scores](../reports/ledger-122/final-summary.json) · [log](../reports/ledger-122/final.jsonl)

| Correct claims, 8 per domain | 120 path | Direct A/B | Short reasoning | **Ledger** | Ledger + direct agree |
|---|---:|---:|---:|---:|---:|
| Entity | 4 | 4 | 6 | **8** | 4 |
| Conflict | 3 | 3 | 8 | **8** | 3 |
| Retrieval | 6 | 6 | 6 | **8** | 6 |
| Conversation | 5 | 5 | 7 | **8** | 5 |
| Editing | 5 | 5 | 6 | **8** | 5 |
| Extraction | 8 | 8 | 8 | **8** | 8 |
| Math | 0 | 4 | 8 | **8** | 4 |
| Tools | 0 | 4 | 5 | **8** | 4 |
| Missing | 5 | 5 | 6 | 7 | 4 |
| Planning | 0 | 6 | 5 | 6 | 6 |
| Software | 0 | 4 | 7 | 6 | 2 |
| Time | 0 | 5 | 5 | 4 | 3 |
| **Correct /96** | **36** | **59** | **77** | **87** | **54** |
| False support | 3 | 4 | 11 | 0 | 0 |
| False rejection | 17 | 33 | 8 | 3 | 2 |
| Review | 40 | 0 | 0 | 6 | 40 |

The predeclared improvement gate passed; the all-green gate failed. Against short reasoning, the ledger alone was right on 16 claims and reasoning alone on 6. Reasoning was better on software and time.

## What went wrong

- **Planning, 2 false rejections and no warning.** "Step A needs B done first" was transcribed with the order reversed, in both subjects with that wording. Checking that names occur in the text cannot catch a reversed relation. `direct` agreed with both errors.
- **Time, 4 reviews.** For "day X through day Y" the model calculated a duration instead of copying the last day. The check rejected both ledgers; one calculated duration was right, one wrong.
- **Software, 2 reviews.** The model wrote `below_or_equal`, which is outside the allowed values.
- **Missing, 1 false rejection.** The ledger said "384 cents" and the claim said "384". This is a unit-handling defect in the comparison code.

These were not fixed during the original evaluation. The final set is now used; any repair needs new cases.

## Limits

- Four subjects per domain, two claims each, and only two wordings per domain. Claims within a subject share one ledger, so 87/96 is really 42 of 48 subjects fully right. An 8/8 domain is weak evidence of reliability.
- One team wrote the cases, formats and executor with sight of each other. The cases are synthetic and the domain is supplied, not detected.
- The ledger arm had a worked example and a domain format that the reasoning arm lacked, so this does not isolate the ledger as the cause.
- The 120 path scores zero in five domains because its closed grammars do not accept new wording. It reviewed them as designed; it did not answer wrongly there.
- Requiring agreement with `direct` cost 33 correct decisions and removed only one of the three errors.

## Accounting

Final: 240 calls planned, started and finished, no retries or errors, 367.4 s of timed inference: direct 48.0 s, ledger 180.1 s for 48 calls, reasoning 139.3 s for 96 calls. The ledger is therefore slower per call, and slower in total here. Qwen3-4B, CPU BF16, 4 threads, no GPU or hosted use. Two of 96 reasoning answers needed the forced readout. Development took a further 150.1 s of inference.

Replay the corrected scoring without weights: `python -B -m tools.model_checks.ledger_122 audit` or `make audit-domains`. To reproduce the original table use the same module command at `be043a0`.
