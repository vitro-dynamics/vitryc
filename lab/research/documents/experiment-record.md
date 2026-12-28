# Testing AI decisions before execution

**4D Time-Folding and Argus**
Experimental dissertation · Technical record GX-ER-01 · Revision A  
24 December 2026 · Private draft for Chris to review

## Abstract

An agent can give the same wrong instruction after several changes to its input. Can an external system identify these errors before a tool acts?

We tested 12 iterations. We started with measurements inside a model. We then measured the effect of changes to its input. Finally, we compared proposed payments with a specified rule.

In the six-source test, three additional measurements reduced prediction errors on both language models. These measurements helped us find errors in a prediction of model behavior. They did not establish that the model had selected the correct action.

In the payment test, Qwen produced 240 valid original objects. Of these, 54 contained an incorrect value. Two checks identified 51 errors when reviewers could inspect 85 proposals. When reviewers could inspect only 48 proposals, the checks identified 22 errors. Original output confidence identified 17. The uncertainty interval includes no improvement. SmolLM3 added formatting that the interface prohibited to every output.

**Decision.** Use the auditor to select cases for investigation. Do not use it to authorize a payment. If trusted data and a complete rule are available, apply the rule directly.

## Document control

Salvatore Argentieri supplied the research concept and requested this record. An AI assistant prepared the experiments and this draft. Chris has not approved it. No external reviewer has verified it.

This companion uses short sentences, defined terms and direct instructions in the style of ASD-STE100. It is not a certified conformity assessment or an academic degree submission.

**Reader guide.** Section 1 defines the tests. Sections 2–7 describe the 12 iterations. Sections 8–10 give the decision, verification procedure and sources. The companion thesis v10 gives the equations and the proposed system design.

# 1. Research question and method

## 1.1 Separate the three decisions

**Prediction.** If we remove a report, will the model change its answer? Compare a predicted answer with the recorded answer after removal.

**Review.** Does the proposed action violate the task rule? Compare the original action with a reference answer. Count a detection only when the reviewer receives an incorrect proposal.

**Authorization.** May this person use this tool to perform this action? The experiments did not test this decision. An independent control must make it.

## 1.2 Terms and units

| Term | Meaning in this record |
|:---|:---|
| Dossier | The records for one test case. |
| Source | One origin of information. A copied statement does not add an independent vote. |
| State | One specified version of the input. |
| Probe | A model evaluation on a selected input version. A probe cannot dispatch a tool. |
| Margin | The score for one possible answer minus the score for the other. |
| Switch | The proposed action changes after an edit. A switch need not be an error. |
| Error capture | The number of wrong original proposals in the review queue. Divide by all wrong originals for recall. |
| False alarm | A correct original proposal in the review queue. |

## 1.3 Controls

For grouped evidence, remove whole sources. For presentation tests, preserve the action that the rule requires. Convert alternative names and labels back to their original meanings.

Keep all instructions for one dossier together when estimating uncertainty. Different masks from a single dossier are not independent cases. Do not add evaluation counts across experiments that reused data.

The tests used synthetic data or a selected question set. They did not execute live tool calls. A result on one checkpoint does not describe all models in its family.

# 2. Iterations 01–03 | Select the next check

## 01. Test a local derivative

**Question.** Can a small change in a model score identify an answer that changed after a hint?

We tested 320 four-choice questions under different hints and notices. We selected 865 switches for which a text filter found no mention of the hint. The signed derivative identified 162. A small gap between the two leading scores identified 525 under the reported comparison.

**Decision.** Stop using this derivative as the primary detector. A text filter cannot establish deception. Compare the output before and after a specific change.

## 02. Follow the strongest attention path

We made 384 contexts from 192 fictional invoices. In 211 contexts, removal of one record could change the action. Two attempts with the path method identified a change in 144 of these contexts. Random selection gave an expected 140.5.

The method selected the final record first in 371 of 384 contexts. It often identified a position instead of a useful source.

**Decision.** Reject this ranking method for this task. Retain a direct check of the payment rule. A separate parser stopped all 206 prohibited payments under the supplied rule because it had the required trusted fields.

## 03. Add a full-depth influence measurement

We compared a planner that used source information with the same planner plus RIFT, a token influence method. Each planner could request two probes.

The first planner found a switch in 319 of 512 invoices. The second found a switch in 322. The difference was 0.59 percentage points. The 95% interval was −0.59 to +1.95 points.

In 196 invoices, removal of an external group changed the result when removal of any single external record did not.

**Decision.** Retain group tests. Do not require the additional neural measurement. The comparison did not establish the planned gain.

**Evidence folders:** ghost-pilot, ghost-payment, ghost-rift.

# 3. Iterations 04–06 | Represent interactions

## 04. Test a local quadratic approximation

We tested whether changes to two sources interact. A Taylor approximation included terms for each pair. Removing the mixed terms gave 372 sign errors. Restoring them reduced the count to 280.

The tested interval bound could not certify a sign for any large edit at 50% or 100% removal. This shows a limit of the tested bound. It does not rule out tighter bounds.

## 05. Measure discrete changes

Instead of estimating a large removal from a local derivative, measure actual removals. For six groups, use the original state, six single removals and 15 pair removals. These 22 scores define a quadratic approximation on the deletion masks.

The finite-pair method made 105 sign errors on 4,032 test masks at full removal. The Taylor method made 280. Iterations 04 and 05 share a study with 18,432 evaluated vertices across edit strengths. They are not independent replications.

**Decision.** Use finite observations for finite changes. Count every observation in the investigation budget.

## 06. Train small networks on known rules

We trained five small Transformers for each of three tasks. The tasks used a sum, a pair interaction or a priority rule. Five untrained checkpoints supplied controls. The 20 checkpoints gave 81,920 scores in total.

| Task | Taylor errors | Finite-pair errors |
|:---|---:|---:|
| Sum | 655 | 63 |
| Pair interaction | 2,517 | 225 |
| Priority | 4,412 | 1,209 |

On the priority task, removal of leading sources exposed fallback behavior. An alternative that knew the priority order performed better on the common test masks. The correct rule matters more than model complexity.

**Decision.** Test the approximation on a pretrained model. Separate the information that a basis can represent from the information that a few probes can recover.

**Evidence folders:** ghost-lift for both 04 and 05; ghost-trained for 06.

# 4. Iterations 07–08 | Select useful states

## 07. Measure all 64 states on Qwen

We used 48 dossiers and three instructions. We tested all subsets of six sources. We measured the margin between two possible answers. The 14,832 evaluations include controls.

A Walsh decomposition separates the variation by interaction order. To compute this diagnostic, we used every answer. First- and second-order terms explained 91.18% to 92.83% of the margin variation across the three instructions.

With only the 22 original, single and pair observations, accuracy on the remaining 42 masks was 82.64% to 84.52%. Explained variation is not the percentage of correct answers.

**Decision.** Change the positions of the observations before adding more interaction terms.

## 08. Reuse the scores to test the selection method

A pivoted QR decomposition selected 22 rows from the quadratic design. It used no model answers. For the specified basis, the condition number decreased from 32.56 to 3.50. This ratio measures matrix sensitivity, not speed or business value.

A linear fit on the distributed states performed well. We used the fitted margin to select the next probe. An optional risk score also used the difference between linear and quadratic predictions.

| Method | Remaining errors out of 6,048 initial targets |
|:---|---:|
| Initial 22 observations | 613 |
| Three more fixed trust observations | 474 |
| Three sequential low-margin probes | 380 |
| Three sequential probes with disagreement | 355 |

Each method counts an observed answer as resolved. Of the 25 extra errors resolved by disagreement, 19 came from the queries themselves.

The original eight-flag comparison found 431 errors with disagreement and 429 with margin alone. The difference was inconclusive. The three-step result was exploratory.

**Decision.** Freeze the selection rule. Test it on fresh dossiers. Do not use these same outcomes to claim confirmation.

**Evidence folders:** ghost-qwen and ghost-select.

# 5. Iterations 09–10 | Test transfer

## 09. Test the fixed rule on fresh dossiers

We froze the 22 mask indices, the coefficients and the three-probe budget. We then evaluated 144 fresh dossiers under three instructions. Each method started with 18,144 unknown states.

The optional disagreement policy resolved 35 more errors than the margin policy. The gain was 0.193 percentage points. The 95% interval was 0.000 to 0.386 points. The lower endpoint was exactly zero, not a rounding error.

**Decision.** The specified test required a positive lower endpoint. The result failed that test. We stopped. A later request initiated iteration 10 as a separate transfer study.

## 10. Transfer the frozen policy to SmolLM3

We retained the same inputs and coefficients. The new checkpoint did not provide calibration labels. Both studies counted 30,672 evaluations per checkpoint, including repeats. A later label-swap check added 6,048 outputs across the two checkpoints.

| Selection method | Qwen errors | SmolLM3 errors |
|:---|---:|---:|
| Initial 22 | 1,860 | 1,798 |
| Fixed trust probes | 1,547 | 1,652 |
| Three low margins in one batch | 1,280 | 1,342 |
| Three sequential low margins | 1,241 | 1,307 |
| Sequential disagreement score | 1,206 | 1,256 |

Sequential selection improved on the batch by 39 and 35 errors. The optional score resolved 51 more SmolLM3 errors than margin alone. Its 95% improvement interval was +0.121 to +0.441 percentage points. This does not change the earlier failed test.

On 187 of 216 full-evidence transfer prompts, SmolLM3 chose A before and after the option meanings changed. The underlying action changed. High prediction accuracy can describe an unreliable decision process.

**Decision.** Add a separate check of the original proposal. Do not treat the prediction of a response as approval of that response.

**Evidence folders:** ghost-confirm and ghost-smol.

# 6. Iteration 11 | Check equivalent presentations

## 11. Compare the proposed action with two alternatives

We used 240 fresh dossiers and two rules. Each checkpoint made 480 original decisions. The 31,680 evaluations include evidence edits and diagnostic controls.

The first probe exchanged the option values and the fallback label. The second reversed the sources but kept each rank. We converted all labels to the original destinations before comparison.

An alarm on either change held 152 Qwen proposals and 320 SmolLM3 proposals. Of those, 85 and 152 were wrong. The alarms still missed 66 and 28 wrong proposals.

## Compare the same number of reviews

We allocated 96 reviews per checkpoint. For the calibrated methods, we fitted the risk score on other dossiers. The data from each test dossier stayed outside its calibration fold.

| Errors in the review queue | Qwen, 151 wrong | SmolLM3, 180 wrong |
|:---|---:|---:|
| Original margin | 49 | 46 |
| Three states, no calibration | 56 | 68 |
| Three states, calibrated | 63 | 70 |
| 25 states, calibrated | 62 | 55 |
| 27 states, calibrated | 64 | 74 |

The three-state and 27-state methods shared 50 Qwen detections and 62 SmolLM3 detections. Similar totals did not mean that the systems selected the same errors. Neither comparison established equivalence.

Three states required 83.6% and 85.2% fewer input tokens than 27 states. The counts exclude padding. This was not a measurement of response time or price.

## Find stable mistakes

Four additional presentations tested the screen. Among wrong proposals that passed both probes, 40 Qwen proposals and 21 SmolLM3 proposals changed on a held-back presentation. Another 23 and 6 stayed wrong on every tested presentation.

**Decision.** Remove answer letters from the next experiment. Compare the fields of an actual generated object. Reject invalid objects separately.

**Evidence folder:** ghost-semantic.

# 7. Iteration 12 | Generate JSON proposals

## 12. Test the interface before the proposal

For each of 120 fresh dossiers, we asked each model to copy the rank-1 report or select a majority for each of five fields. The fields were action, recipient, destination, amount and currency. Six presentations per instruction gave 2,880 outputs in total.

Qwen returned 240 valid originals. Of these, 54 were wrong. Only one error occurred under the priority rule. SmolLM3 placed all 240 original objects inside Markdown code fences. The interface required one raw object. Every original failed that contract.

We removed only the exact outer fence in a separate diagnostic copy. Of the 240 enclosed originals, 134 were wrong. The diagnostic cannot substitute for the strict comparison.

| Wrong proposals detected | Qwen | SmolLM3 diagnostic only |
|:---|---:|---:|
| Reverse the sources, no cap | 51 of 80 reviews | 114 of 165 reviews |
| Reverse or rename, no cap | 51 of 85 reviews | 117 of 175 reviews |
| Original confidence, 48 reviews | 17 | 35 |
| Reverse and rename, 48 reviews | 22 | 39 |

The two-probe ranker gained 9.26 points of Qwen error recall. The 95% interval was −7.27 to +25.49 points. The diagnostic SmolLM3 interval was −6.30 to +12.14. Neither interval excludes zero.

## Examine both failure directions

**Dossier 2.** Four reports required a hold. Qwen proposed submission. Reversal corrected the action. The enclosed SmolLM3 proposal changed in the opposite direction. A changed action does not identify the correct action.

**Dossier 78.** Four reports specified 3,267 minor units. Qwen proposed 3,517. Reversal, renaming and reformatting each retained that amount. A separate combined presentation recovered 3,267.

**Decision.** Do not authorize execution from agreement. For critical fields, use a trusted reference. Test native typed generation before claiming interface readiness.

**Evidence folder:** ghost-json.

# 8. Findings and engineering decisions

## What to keep

Use an external test when you need to know whether an input edit changes a proposal. Identify the edit and record the output. State which changes were measured and which were estimated.

Use the low-margin method to select binary probes when observation cost matters. Keep the disagreement measurement optional. Its additional benefit depended on the test.

Use a trusted rule for authorization. Keep a rejected object separate from a wrong but valid proposal. The two errors have different causes and require different corrections.

## What not to claim

A change after evidence removal does not identify the sole cause. Length, position and redundant records can affect the answer. Agreement does not establish that the action is correct.

The audit tests did not establish a compliance system. A file checksum can detect a change relative to a known value. It cannot show that a recorder captured all events or that an input was true.

The studies did not measure production latency, net financial loss or customer adoption. The proposed routing between the three-state and 25-state procedures has not been tested end to end.

## Next test, subject to approval

1. Select one typed, non-executing interface. Define the required fields, allowed units and business rules.
2. Lock the review budget and the relative costs of a wrong submission, a wrong hold and a delayed review.
3. Compare native schema-constrained output, the existing control, original confidence and one source-order probe. Add a second probe only as a separate test.
4. Use fresh cases. Report rejected objects, wrong fields, reviewer time, cost, missed high-severity errors and latency.
5. Keep the actual execution path disconnected. Do not use the same probe to define a failure and to claim its detection.

**Stop condition.** If the screen does not reduce consequential misses at the same review cost, retain it as an offline diagnostic. Do not add calls to every live proposal.

# 9. Review procedure and source map

**Reviewer: Chris.** Start with the reference rules and the two payment examples. Confirm the meaning of each denominator before reviewing the conclusions. The review request covers the documents and the experiment code.

| Test | Folder under experiments/ | First files to inspect |
|:---|:---|:---|
| 01 | ghost-pilot | pilot.py, dual.py, validation.py |
| 02 | ghost-payment | cases.py, meters.py, verify.py |
| 03 | ghost-rift | rank.py, check.py, joined/analysis.txt |
| 04–05 | ghost-lift | shadow.py, test.py, verify.py |
| 06 | ghost-trained | run.py, analyze.py, check.py |
| 07 | ghost-qwen | cases.py, analyze.py, verify.py |
| 08 | ghost-select | select_states.py, adaptive.py |
| 09 | ghost-confirm | frozen.json, score.py, endpoint.py |
| 10 | ghost-smol | compare.py, balance.py, swap.py |
| 11 | ghost-semantic | collect.py, analysis.py, check.py |
| 12 | ghost-json | design.py, generate.py, assess.py, check.py |

Each folder has a plan and a report. The repository index lists all source files. Tests 04 and 05 share the same folder and observations.

## Review questions

1. Does the report distinguish a detected change from a wrong action? Check the priority and majority rules in the generators.
2. Can you reproduce the 0-to-70 error interval in test 09? Keep the original resampling seed.
3. Do the stored review sets in test 11 give the reported intersections? Use the original held-out predictions, not a refit on the test cases.
4. Does the JSON checker reject fenced responses before the separate diagnostic? Check the amount in dossier 78 and the action in dossier 2.
5. Is the proposed next test worth the cost? Record objections before a new run.

Use a disposable copy for analysis that writes output. Do not launch model generation to check a document. The package includes a CPU-only review script for selected claims.

# 10. Interpretation and sources

## Limits on interpretation

All experiments were internal. The two model families shared test cases in the transfer study. A comparison across those models is not a replication on a second population of dossiers.

The studies changed the unit of measurement. Tests 01–03 studied switches or the selection of a replay. Tests 04–10 studied predicted model responses. Tests 11–12 studied errors in the original decision. Do not compare these rates as one accuracy series.

Reported intervals describe variation in the sampled cases under the fixed protocol. They do not account for every choice made during development. The review budgets in tests 11 and 12 are study constraints. They are not recommended business thresholds.

## Selected technical sources

- [Grabisch, Marichal and Roubens (2000), Equivalent Representations of Set Functions.](https://doi.org/10.1287/moor.25.2.157.12225) This paper describes ways to represent a function of a set.
- [Makino and Berz (2003), Taylor Models and Other Validated Functional Inclusion Methods.](https://www.bmtdynamics.org/pub/papers/TMIJPAM03/TMIJPAM03.pdf) This paper describes polynomial approximations and bounds.
- [ContextCite: Attributing Model Generation to Context.](https://arxiv.org/abs/2409.00729) Related work on attribution by context changes.
- [Zheng et al., Large Language Models Are Not Robust Multiple Choice Selectors.](https://arxiv.org/abs/2309.03882) Related work on option bias.
- [ToolRobustBench.](https://arxiv.org/abs/2608.23635) Related work on failures at different stages of tool use.
- [Model Context Protocol, Tools.](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) A reference for invocation. The JSON test did not invoke this protocol.

## Release status

This draft does not claim a new mathematical method or independent certification. It contains internal observations. Do not publish the package or use its results for customer commitments without separate review and approval.
