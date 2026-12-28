# Argus — implementation and competitive assessment for Sal
24 December 2026 · Private decision memo · Companion to thesis v10

**Decision: fund a narrow, read-only prototype and buyer discovery. Do not sell a payment authorization system or a compliance guarantee.** The project has reproducible experimental code and decision examples. It has not established deployable economics, integration reliability, purchaser demand, or lower losses. No live connector, trusted receipt chain or end-to-end intervention policy was validated in this research.

## Offer to test

Help the team deploying a finance agent answer: “Which proposed actions change when the same evidence is presented differently, and what should reviewers inspect before release?” First buyer hypothesis: an AP automation vendor or internal agent platform team that already owns an approval queue, trusted vendor master and adjudicated outcomes. Begin with the artifact the buyer can inspect: a regression report on previously resolved proposals, not an automated blocker.

A useful demonstration has two contrasting rows. On Qwen dossier 2 the action changed from submit to hold when evidence order changed. On dossier 78 the action survived reversal, renaming and reformatting with the wrong amount. The trusted rule must catch the latter. The product should expose the changed field and underlying records, not assume the alternative proposal is right.

## Evidence that changes the build

- **Review allocation matters.** At 24 reviews per rule (48 total), reversal plus renaming found 22/54 Qwen errors versus 17 with original confidence. The 95% paired recall-gain interval was −7.27 to +25.49 points. In the high-consequence slice, both caught only 5/10 incorrect submit-instead-of-hold decisions. Pooling review slots after seeing results is exploratory.
- **Test reversal first.** On the same Qwen outputs, reversal alone flagged 51 wrong plus 29 right, versus 51 wrong plus 34 right with renaming too. At the cap it caught 21 vs 22. This is a candidate baseline, not a universally optimal probe. Do not reverse chronological or last-write-wins data. Never rename real beneficiaries without a tested identity-preserving mapping.
- **The contract comes first.** SmolLM3 fenced all 240 original objects. The strict interface must reject them. Removing fences offline yielded 134 content errors and no decisive fixed-budget gain. Native typed generation is an untested next step.
- **Use the 25-state method for diagnostics, not every transaction.** Its demonstrated target is the model's binary response to source removal, not the correctness of a multi-field call. No corresponding 25-state JSON arm was tested. Three parallel JSON views used nearly three times the original-only tokens. Production latency and unit costs are unknown.

## Build order and decision gates

1. **Offline typed replay.** Implement one versioned proposal type, strict validator and read-only mock tool. Retain original responses, canonical fields, model/template versions, evidence identifiers, policy inputs, timestamps and comparison results. Separate invalid output, actual policy conflict, presentation instability and missing evidence. Route known rules through a trusted deterministic checker, not language-model voting. No execution capability in replay.
2. **Human-review prototype.** Show a field-level diff and the explicit reason for checking it. Compare rules alone, existing review policy, confidence if available, one admissible reversal, and two probes. Use native structured outputs and at least one intended production model. Record review time and reviewer outcome. Treat unavailable log probabilities as missing, not zero risk.
3. **Historical evaluation with a design partner, only after data permission.** Establish the current volume, realistic error prevalence, adjudication process and relative harm of incorrect submits, incorrect holds and changed amounts. Lock a forward-in-time test set and one review allocation before outcomes. Compare at the same reviewer minutes and enforcement policy. No customer data or outreach is authorized by this memo.
4. **Shadow pilot only if evidence supports it.** Capture proposed calls without changing or dispatching them. Keep existing enforcement authoritative. Report dangerous mistakes missed, valid actions delayed, invalid rate, cost per extra true catch, p50/p95 latency and reviewer agreement. Test failures and missing inputs. Use independently assessed outcomes, not the auditor's own verdict as labels.
5. **Go/no-go.** Require a credible reduction in severity-weighted residual errors relative to the strongest incumbent at a fixed budget, with uncertainty and acceptable latency/cost agreed in advance. If gains disappear, retain the offline regression tester and drop always-on extra calls. Before any blocking deployment: independent authorization, action-bound approvals, idempotency, durable decision/outcome records, isolation, privacy and retention review, failure handling and rollback. A replay must never create a real second write.

## Competitive position

Public product documentation checked 24 Dec 2026; these are capability comparisons, not hands-on benchmarks or proof that any feature is unique.

- [AWS AgentCore Policy](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html) evaluates requests at an external gateway with deterministic policies. [Portkey MCP guardrails](https://portkey.ai/docs/aigw/product/mcp-gateway/guardrails.md) inspect tool arguments before execution and outputs afterward. Integrate with existing enforcement rather than build another general gateway.
- [LangSmith evaluations](https://docs.langchain.com/langsmith/evaluation-concepts) and [annotation queues](https://docs.langchain.com/langsmith/annotation-queues) already cover evaluation, traces and reviewer workflows. Export findings into those systems rather than competing on a generic dashboard.
- [AppZen's AP control guidance](https://www.appzen.com/learn/payment-fraud-detection-before-invoice-is-paid) emphasizes vendor-master and prior-payment checks. An AP buyer will compare against this deterministic baseline and existing exception review, not an unmonitored LLM.
- [ToolRobustBench](https://arxiv.org/abs/2608.23635) and [Prism](https://github.com/Jbase16/prism) are relevant prior art on perturbations and replay. The commercial hypothesis is a tested library of permissible workflow transformations, adjudicated field-level failures and high-value review prioritization. The math or an audit log alone is not a demonstrated moat.

**Next business decision:** identify one workflow owner willing to provide authorized historical examples, baseline review costs and a success threshold. Without that, stay in offline testing. Do not price or claim ROI based on token ratios from the A/B experiment.
