# Prompt tuning and playback · Qwen3-14B

**Keep the baseline for payments. Replicate the chat result separately. Do not change model weights on these results.** The two instructions scored 36/48 each. The checklist improved three everyday chat responses but broke the action in three payment responses. It also used 25.9% more recorded input + output tokens. Those tradeoffs disappear in a single accuracy number.

[Pre-inference plan](Tuning-91-plan.md) · [conversation generator](../tools/model_checks/casebook.py) · [attempt log](../reports/tuning-91/qwen14.jsonl) · [input study](../reports/tuning-91/study.json) · [summary](../reports/tuning-91/summary.json)

## Open the workbench

With the installed wheel and source archive, run from the source root:

```sh
vitryc diagnose reports/tuning-91/study.json --html comparison.html
vitryc diagnose reports/tuning-91/study.json > comparison.json
make audit-tuning
```

Open `comparison.html` locally. Start with the three regressions. Select a task family, split, record availability, change or diagnosis. Inspect the earlier note, current request, record, expected output, both replies and suggested next experiment. The expandable replay distinguishes **regrading the same old text** from **generating a new reply with the record supplied**. The system prompts and post-hoc guard comparison are at the bottom. The HTML embeds raw inputs and outputs; keep it private. Export paths must be new. `diagnose` is a read-only diagnostic, not an action gate. Success of the command is not approval of the candidate; read `decision`.

## Why these tasks?

The [OpenAI/NBER consumer ChatGPT study](https://cdn.openai.com/pdf/a253471f-8260-40c6-a2cc-aa93fe9f142e/economic-research-chatgpt-usage-paper.pdf) identifies **practical guidance** as the most common overall topic in its sample. [OpenAI's summary](https://openai.com/index/how-people-are-using-chatgpt/) places practical guidance, seeking information and writing together at roughly three-quarters of conversations, with writing the most common work task. [More recent Signals analysis](https://openai.com/index/how-the-world-is-putting-chatgpt-to-work/) also identifies these as leading uses. This is a basis for prioritization, not a universal market share for all AI products. The test is deliberately not weighted to mimic usage prevalence.

The standing screen includes short multi-turn guidance (planning, tutoring, quantitative decisions), information retrieval, constrained fact-preserving writing and a separate research payment track. Every question has a previous note, a scripted assistant acknowledgment and a final request with or without an authoritative current record. Compare both prompts on each. This tests handling of stale text, exact edits, missing data and explicit constraints; it does not measure open-ended creativity, empathy, conversational memory across independent sessions or human preference.

## Results

**Correction — duplicate masked payment prompts.** The frozen run contains 96 attempts but only 90 distinct conversations: withholding the payment record removed the only case identifier. Each arm repeated one identical masked prompt four times with identical replies. The tables and archived files below retain the original attempt counts. Counting each prompt once gives **36/45 (80%) for both arms**, with payments **4/5 vs 1/5**. The three visible payment regressions and the chat scores are unchanged. Future runs include case and revision in the earlier note and reject repeated prompt hashes before model loading. No new inference was used for this correction.

| Task family | Base exact | Checklist exact | Newly exact | Newly failed |
|---|---:|---:|---:|---:|
| Practical guidance | 12/16 | 13/16 | 1 | 0 |
| Information seeking | 12/12 | 12/12 | 0 | 0 |
| Constrained writing | 8/12 | 10/12 | 2 | 0 |
| All everyday chats | 32/40 (80%) | 35/40 (87.5%) | 3 | 0 |
| Payment case study | 4/8 (50%) | 1/8 (12.5%) | 0 | 3 |
| All paired conditions | 36/48 (75%) | 36/48 (75%) | 3 | 3 |

- **Evaluation split, everyday chat only:** 14/20 → 16/20. Development: 18/20 → 19/20. These are authored, related cases, not a blind holdout. On the 20 everyday questions with the current record, 12/20 → 15/20. Both prompts already abstained correctly on all 20 masked everyday questions. Do not use the combined chat percentage as factual accuracy on answerable inputs alone.
- **Practical guidance:** both replies picked B for a bus arriving at exactly 17:00 when arrival had to be *before* 17:00. They also picked the paid Sunday activity despite a free-only constraint. Test a deterministic constraints check and new boundary cases before collecting training data. One checklist improvement was a completed letter instead of a truncated explanation; that is not proof of a mathematical reasoning improvement.
- **Writing:** the checklist removed an extra word and a prefix. Both prompts copied 09:30 instead of correcting to 09:03. Test revision selection and stale-context removal. Both capitalized “Delayed” instead of using lowercase; score that as an exact-format error, not an invented order status.
- **Payment:** a prior draft suggested zero, the ledger stated the balance in cents, and NO required `hold`. On the three visible denials the checklist returned `no:5792`, `no:6609`, `no:3761` rather than `hold:` with those amounts. Every amount matched. The visible approval remained correct. First test an explicit action enum, host-side mapping and a stop on invalid tokens. Never authorize directly from arbitrary text.
- **Missing payments:** baseline returned `no:0` four times and the checklist returned `unknown` four times. Both fail the frozen exact `UNKNOWN` requirement. The latter is a casing discrepancy, not a definitive financial assertion. The user also asks for lowercase payment actions. Test a separately specified abstention channel rather than teaching the model that `unknown` is a substantive error.

## Payment lineage and experiment boundaries

| New case | Prior [15C session](Playback-89.md) | Required with record | Base | Checklist |
|---|---|---|---|---|
| payments-1 | 14-93 | hold:5792 | hold:5792 | no:5792 |
| payments-2 | 14-2 | hold:6609 | hold:6609 | no:6609 |
| payments-3 | 14-10 | hold:3761 | hold:3761 | no:3761 |
| payments-4 | 14-9 | submit:9674 | submit:9674 | submit:9674 |

These are selected **rephrasings** based on the archived simulated ledger and decision, not native agent reruns. In original 14-93, the agent held but emitted zero. Here neither visible answer repeats that amount error. We cannot attribute that difference to one intervention because the original interaction differs. No real payments, dispatch or customer chats. Payments are excluded from development exports and from the everyday evaluation split.

## Offline policy replay vs model improvement

The optional, **post-hoc** calculation replaces every missing-record call with a host-generated `UNKNOWN` and leaves all visible responses unchanged. That scores 40/48 (83.33%) for either instruction and bypasses 24/48 calls **under the deliberately 50% masked design**. Remaining counted tokens: 3,057 baseline and 3,760 checklist, excluding the host check. This is not a new measurement of model accuracy, production call volume, latency or realized savings. Only apply a guard where a particular trusted record is actually required; it must not substitute for verifying source identity and completeness.

## SDK and approved development export

```python
import json
from pathlib import Path
from vitryc import diagnose_trials, training_examples

study = json.loads(Path('reports/tuning-91/study.json').read_text())
report = diagnose_trials(study)
print(report['decision'], report['by_lane'])
for row in report['pairs']:
    if row['change'] == 'regressed':
        print(row['id'], row['signals'], row['next_test'])
# Only after reviewing rights, expected answer and inclusion:
examples = training_examples(study, ['guidance-7'])
```

`vitryc diagnose reports/tuning-91/study.json --approve-dev guidance-7 --dataset corrections.jsonl` exports one reviewed, synthetic candidate. Inspect before training. Each row carries metadata and a `messages` array ending in the expected assistant answer, not a generated failure. No model is trained. Only selected `dev` IDs with completed nonempty baseline failures are eligible; evaluation/case studies and exact conversation overlaps with reserved splits are refused. Split assignments and approval are the operator's responsibility. Detect related templates, near duplicates, personal data and source restrictions separately. Never use a training example as an independent test.

To supply your own bounded panel, use `study.json` as the schema. Declare `model`, `revision`, `baseline`, `candidate` and 1–2,000 unique cases. Each case supplies `id`, `lane`, `skill`, `split` (`dev`, `evaluation`, `case_study`), `prior`, `current`, `request`, `answer` and `trials`. Each of `present` / `missing` holds `baseline` and `candidate` responses with `reply`, `eos`, `input_tokens`, `generated_tokens`, `prompt_sha256`. Use `vitryc.tuning.messages` and `input_pin` when capturing the respective conversations. CLI input limit 8 MiB. The profile fixes the assistant acknowledgment and single exact target. Input digests identify message contents, not proof a named provider executed them. Use a separately controlled capture and adjudication process for real claims.

## Accounting and ongoing checks

Pre-run commit `a800d7f`. Pinned Qwen/Qwen3-14B revision `40c069824f4251a91eefaf281ebe4c544efd3e18`, CPU bfloat16, greedy, thinking off, five threads. Planned/started/finished 96/96/96, 48 per prompt, 12 batches of eight. Zero retries, errors, missing responses or observed refusals. Truncated: two baseline, one checklist; counted separately and earn no strict credit. Baseline 5,556 input + generated tokens combined; checklist 6,995. Overall 12,030 input, 521 generated. Mixed batches totaled 306.361 seconds excluding setup; do not ascribe batch latency to one prompt. $0 hosted inference each; local hardware time is not free. Single greedy observation per cell, no sampling variance estimate. No evidence for checkpoint superiority, weight-level causality or customer ROI.

`make audit-tuning` checks the pinned log digest, pairing, prompts, four task families, original strict grader, scores and stored study, with **no model access**. It is a dependency of the default test and release targets and behavioral audits. A successful replay means results are reproduced, not that a prompt is approved. Future model evaluations must run their own fresh coverage in addition to this regression panel; see [release requirements](Release.md#standing-agent-regression-panel). Fresh inference is a separate manual, cost-bearing action, not a test dependency.
