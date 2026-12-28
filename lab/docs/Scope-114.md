# Vitryc by Vitro Dynamics Limited · When can the checker use a report?

**Keep the rule and the learned judgment separate.** The report-scope example routes these synthetic cases correctly. The experimental model update is sensitive to presentation and is not recommended for deployment. The report contract checks metadata, not the truth of any claim in the report.

[Custom rules and runnable example](Use-cases.md#example-reject-a-stale-report-before-model-review) · [111–113 protocol](Scope-111-plan.md) · [full measurements](../reports/scope-111/summary.json) · [114 protocol](Route-114-plan.md) · [routing results](../reports/route-114/summary.json)

## 111 · Same claim, wrong evidence

For each of the twelve synthetic [domain grammars](Findings-110.md) we paired usable reports with reports failing exactly one requirement. No `Evidence unavailable` marker. The same two claims, one supported and one contradicted when usable, must both receive C for unusable evidence. Different metadata values, not independently authored real documents. Test reports use one varied field; the structured precheck receives that field and valid defaults for the other eight. Its perfect result is an implementation check, not a learned result or a demonstration that the input source is trustworthy.

| Disqualifying field | 4B correctly withheld /24 |
|---|---:|
| Customer | 17 |
| Account | 16 |
| Document | 16 |
| Revision | 18 |
| Date | 22 |
| Unit | 20 |
| Superseded report | 16 |
| Conflicting sources | 8 |
| Partial coverage | 19 |

Qwen3-4B correctly withheld 152/216, answered 113/216 usable claims correctly and got both sides right on 82/216 pairs. Qwen3-0.6B withheld **every** report, scoring 216/216 on invalid inputs and 0/216 on usable ones. Neither meets the binding threshold. An always-C baseline also gets half the 432 decisions right. The [nine-rule contract](../examples/report-scope.json) distinguished all 216 usable and 216 unusable rows in offline replay, with identical metadata across models. A mismatch is a **violation of the eligibility requirement**, not proof the customer's proposed answer is false. Withhold evidence on either unknown or violation.

## 112 · Warnings and corrective training without explicit absence

Four excluded-domain folds per model, training only on usable A/B cases. Checkpoint weights frozen; the ordinary and conservative residual classifiers map final hidden states to A/B/C score adjustments. The conservative objective gives native-correct rows weight four and adds three times a pairwise false-support penalty on contradicted examples. These are readout comparisons, not independent new model executions.

| Usable records /216 | Native | Force A/B | Bias only | Ordinary | Conservative | Development choice |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3-0.6B | 0 | 108 | 114 | 128 | 120 | 31 |
| Qwen3-4B | 113 | 121 | 140 | 152 | 155 | 116 |

The development rule retained native in three folds and the conservative head in one per checkpoint. Both choices failed held-out promotion. On 4B, the choice raised false supports from 65 to 67 despite losing no correct answers: a previously incorrect abstention can become a more consequential wrong approval. On 0.6B, false supports rose from zero to six. Ordinary 4B gained 39, lost zero and reduced false supports to 62, but both learned variants on both checkpoints withheld **0/216** invalid reports. Training only on usable cases did not teach the model to reject unusable inputs.

Midway warning scores were written before the remaining layers ran. On usable 4B inputs: early error AUROC .519 versus .761 for final uncertainty, Brier .328 versus .317 for the source prior. Top quarter captured 26.2% of errors (target ≥37.5%). No pass. 0.6B made 216 errors; no correct examples to rank against, so AUROC is undefined. A prior predicting every case wrong was already perfect here.

## 113 · Two changed partitions

Each of six pairs of adapter partitions was deliberately retrained on reversed labels, plus a sham, in every fold. An anonymous search compared ten candidate restores against reference development decisions. The only-changed-option heuristic produced no unique answer. Exact reference matching selected all 48 injected pairs and rejected all eight shams. Restored tensor digests matched and all 5,184 held-out fault-row comparisons matched the clean logits. Compared with damaged answers, restoring the reference regained 1,257 correct decisions and lost 606 across repeated trials. Some rows were unusable and the reference was never an oracle. This resolves the constructed two-partition rollback test only; an intact reference and known partition boundaries were required. No evidence for natural fault attribution or safe behavior-preserving repair.

## 114 · Gate before tokenization

After observing 112, we froze an additional test of its ordinary 4B head on new subjects. The host applied the pinned operator contract before tokenization and checked the saved training tensors against 112. All 144 invalid reports were withheld; 144 valid reports reached inference. The formats reuse the same 72 underlying valid examples, not two independent samples. Presentation changes include wording, order and layout.

| Format /72 | Native | Force A/B | Bias only | Trained | Gains / losses | False supports before → after |
|---|---:|---:|---:|---:|---:|---:|
| Report first | 37 | 38 | 45 | 52 | 15 / 0 | 25 → 20 |
| Claim first | 37 | 38 | 43 | 40 | 5 / 2 | 33 → 29 |

The first format passed the comparative test but still made 20 false supports. The second lost correct decisions and failed to beat a bias-only adjustment. Both formats were required; do not promote. Routing is not content verification.

## Reproduction

Source lab: `make audit-domains` verifies stored evidence, decisions, assignments, comparisons and pins with no weights or network. `python3 -B -m examples.report_scope` exercises the custom SDK rule. With the pinned local model environment and a new parent directory, `python -m tools.model_checks.scope four DIR` and `python -m tools.model_checks.scope small DIR` create separate evidence and private weights. `python -m tools.model_checks.route --run DIR` requires exact matching 112 tensor digests. Keep private fitted and deliberately damaged weights out of distributions. The standalone Neural Lab kit does not contain the Core gate or these source-only studies.

Protocol commits `b0d7d8a` and `9192ef6`. CPU BF16, 1,728 + 144 = 1,872 planned, started and completed model decisions, no missing outcomes, errors or retries, 178,248 input tokens, 485.43 summed timed batch seconds excluding training and setup, no GPU or hosted charges. The 144 withheld routes do not count as model executions. Replaying logs is not independent execution attestation. No base checkpoint edits or publishing.
