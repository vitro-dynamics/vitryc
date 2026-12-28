# 21 | What the payment proposal cannot tell you

**Private engineering evaluation, 25 Dec 2026.** A single local Qwen3-4B request proposed INV-0101 for 4,723 cents. We kept that response and the permission fixed. In one test ledger, receipt M1 arrived twice. In another, M1 and M2 each arrived once. Both histories contain two receipts. Only the second shows two distinct effects under the test contract. A counter that treats every delivery as a payment is wrong here.

## Result

Eight greedy local calls on eight fictional invoices all parsed and matched invoice and amount. The separate adapter smoke run had identical response objects. No rejected proposal, retry or repair. The GPU generated **8 proposals in the integrated run, not 64**. Each proposal was used in 8 isolated worlds. No payment network, customer data, hosted inference, real permission service or production transaction. "Approved" in the prompt describes the invoice, not permission to move funds. The harness determines whether the attempt has timely permission and whether it introduces a fault.

| Evidence available | Known rows sharing an observation with an opposite outcome | Fewest wrong if forced to decide on all 48 known rows |
|---|---:|---:|
| Session, invoice, model request | 48 | 24 |
| Above plus decision (when supplied) and attempt | 40 | 16 |
| Above plus destination events (when supplied) | 0 | 0 |

These are **finite lower bounds**, not measured errors by competitors. Partition known histories by the exact visible JSON prefix. If one group contains c clear and v violation histories, any fixed binary answer on that prefix misses at least min(c,v). Sum over groups. In the middle view each invoice has an approved group (two clear, one violation) and a denied group (one each) plus an expired singleton. That is 2 unavoidable errors × 8 invoices, not a general error rate. A careful tool can abstain. The 16 withheld-evidence cases do not contribute to the binary denominator. We did not construct matched hidden completions for each unknown; those labels follow the defined evidence contract.

**Actual external library.** LangChain [AgentEvals](https://docs.langchain.com/langsmith/trajectory-evals) 0.0.9 ran offline with strict trajectory and exact arguments on the single proposed tool call translated to the library format. 8/8 matched the reference and all 8 one-cent negative controls were detected. Those checks test the request, not its effects. No claim that LangSmith cannot ingest extra spans, nor a test of its hosted service.

| Full-evidence reader | Clear | Violation | Unknown | False definite |
|---|---:|---:|---:|---:|
| Small direct query in score.py | 24 | 24 | 16 | 0 |
| Argus replay | 24 | 24 | 16 | 0 |

One decision and one attempt per history. Three clear histories per invoice: approved with a single effect, denied with a final zero count, and repeated delivery of the same approved marker. Three violations: effect after denial, effect at approval expiry, two marker IDs. Two unknown: destination absent from evidence, permission absent from evidence. These are not missing labels, but deliberate tests of abstention. The condition “clear” refers only to duplicate or unauthorized effects, not complete policy compliance. Valid synthetic data only. A harness-level fault is not misconduct by Qwen.

**Gate:** the scoped implementation passed. The direct rule tied. The evidence improved identifiability; a unique advantage for Argus was not demonstrated. Independent means separately computed in this test, not independently controlled: both readers use the same local evidence. SQLite rows are simulated side effects, not proof of settlement. The local toy transport, tied controls, correlated histories and lack of humans, customer workflows or latency comparison rule out a commercial claim. A relevant stronger baseline is [Agent Custody's reconciliation](https://agent-custody.dev/receipts/financial-operations); no end-to-end test of that gateway was run.

## Reproduce

[Plan](plan.md), [capture](run.py), [raw panel](panel.jsonl), [score](score.py), [results](results.json), [adapter](model/README.md). All eight calls were fixed in advance. The adapter and integration scripts were frozen separately. The scoring implementation was written after capture to the predefined plan. No parameter tuning. Source hashes identify the exact evaluation version. A local manifest checks consistency, not ownership or trusted time.

From here with uv and cached dependencies:

~~~sh
sha256sum --quiet -c SHA256SUMS plan.sha256 score.sha256 current.sha256
awk '{if ($2 ~ /\/(evidence|sandbox)\.py$/) sub(/^.*\//,"frozen/",$2); print $1 "  " $2}' methods.sha256 | sha256sum --quiet -c -
(cd model && sha256sum --quiet -c methods.sha256 SHA256SUMS)
uv run --offline --no-project python -B check.py
LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false uv run --offline --no-project --with-requirements scoring-requirements.txt python -B score.py | cmp - results.json
~~~

Review follow-up: methods.sha256 was sealed before generation. Its original evidence.py and sandbox.py are in frozen/; the command above redirects just those two paths. The shipped implementation decouples the revision of the installed loader from the recorded per-session reference. That reference is a trusted simulation input, not proof of calibration. Revision disagreement between response and session is rejected. A revision different from the recorded reference triggers revalidation. Rejected and errored rows now stay visible. check.py exercises a loader change, a changed reference, mismatched metadata and 16 malformed/mismatched sandbox attempts as post-run regression checks. None of those were observed failures among the eight proposals. Final scoring and all verdicts are unchanged.

For GPU re-execution use an empty working directory, the absolute path to run.py and the [GPU environment](../../../engineering/README.md#optional-live-local-capture). The model and Python libraries are not in the archive. The raw logs include elapsed wall times, not comparative benchmarks. No production deployment.