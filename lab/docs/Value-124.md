# Would anyone choose Vitryc over SQL? · 27 December 2026

**Recommendation: run a private shadow pilot for contested refund decisions; do not launch another general-purpose agent dashboard.** A real controls gap is plausible. A technical moat and willingness to pay are unproven. No prospective customers were interviewed for this review. Sources below describe product behavior or survey results, not independent efficacy trials.

## The concrete job

A support manager wants to raise the maximum a support agent may refund. Finance wants to know which *issued* refunds exceeded the cumulative order policy, what was known at each decision, and whether today's corrected record changes the answer. Start with the second refund, not a prompt trace. Keep policy eligibility, action attempts, processor result and bank settlement separate.

- [Gorgias Shopify AI actions](https://docs.gorgias.com/en-US/ai-agent-actions-make-changes-to-shopify-orders-757792) describe a per-refund maximum for partial actions, **not a cumulative cap**, and a separate remaining-balance action. An order-level approval requirement is an example merchant policy, not a Gorgias promise. Inspect configuration first.
- [Shopify Refund](https://shopify.dev/docs/api/admin-graphql/latest/objects/Refund) explicitly warns that a refund object alone does not establish success. Check the linked transactions. [Stripe](https://docs.stripe.com/refunds) documents failures and notifications. Use the processor's status reporting before inventing new alerts.
- [EY/Oxford Economics](https://www.ey.com/en_gl/newsroom/2026/12/ey-survey-organizations-with-connected-ai-agent-controls-more-likely-to-report-greater-savings-and-to-reinvest-in-growth) report 41% allowing agents to make or approve material decisions among 1,754 surveyed senior leaders. Their broad incident/near-miss category includes blocked attempts and did not measure severity. [CSA](https://cloudsecurityalliance.org/press-releases/2026/04/21/new-cloud-security-alliance-survey-reveals-82-of-enterprises-have-unknown-ai-agents-in-their-environments) reports 65% reporting an agent-related incident in its online sample of 418 IT/security professionals. Token Security funded and helped design the questionnaire. Neither survey measures refund disputes, losses, small-merchant demand or a Vitryc budget.

## Competitive check

| What the buyer can use today | Overlap and response |
|---|---|
| [Caveat](https://github.com/WSattazahn/caveat-lang), [Covenant Timeline](https://github.com/open-covenant/covenant-timeline) | The closest technical alternatives: preserving past decisions, retractions, corrected evidence, re-evaluation and earlier conclusions. **Do not claim unique correction replay.** Run the same merchant exercise against at least one. |
| [OPA decision logs](https://www.openpolicyagent.org/docs/management-decision-logs), [AWS AgentCore Policy](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html), [Microsoft Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit) | Existing policy infrastructure records inputs and versions or controls tool activity. Ingest what exists; do not sell a replacement gateway solely for enforcing a cap. |
| [Vouchwell](https://github.com/vouchwell/vouchwell), [Obsign](https://github.com/obsign/obsign) | MCP policy gates, approval and verifiable action records already exist. A receipt alone does not establish correct merchant joins or downstream settlement. |
| [Temporal](https://docs.temporal.io/workflow-definition), [Langfuse](https://langfuse.com/), [LangSmith](https://docs.langchain.com/langsmith/run-backtests-new-agent) | Workflow replay, observability and backtests solve genuine but different jobs. Re-evaluating one action with a later correction must not rerun the action or depend on resampling an LLM. |
| [TransformerLens](https://github.com/TransformerLensOrg/TransformerLens), [τ-bench](https://arxiv.org/abs/2406.12045), [Anthropic on agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Model interventions and outcome-based agent tests are established. Keep Neural Lab visibly separate. A changed activation is not evidence that a refund succeeded or a root cause was unique. |

## Study 124 · a substitution test, not a sales benchmark

Run `uv run --no-project --with duckdb==1.5.6 python -B -m engineering.refund_baseline` from the repo. The [query](../engineering/refund_baseline.py) uses in-memory DuckDB with external access disabled. It applies the known Study 71 policy to its **existing**, already normalized 72-case grid. Like Core, the SQL rule only sees an earlier amount if coverage is complete. Failure means no second issuance, not successful fulfillment. This is an implementation cross-check, not a new blind sample or timing test.

| Implementation | Mismatch vs reference / 72 |
|---|---:|
| Action-only amount limit | 6: one false clear, five unsupported clears |
| Explicit SQL with missingness and approval | 0 |
| Vitryc contract | 0 |

**SQL ties.** The matched policy wasn't difficult. No value claim unless the workflow reduces the cost of obtaining, checking and explaining the inputs. A merchant with complete data in one warehouse and rare exceptions may be better served by the query. DuckDB is optional offline analysis, not the transaction journal. See [Postgres and Electric](Electric.md) for a separate sync pilot.

## Proof required before investing further

1. Recruit three teams with recurring refund escalations. Ask for a redacted walkthrough, not access credentials. Record frequency, time, disputed fields, budget owner and the manual decision they would change. If the issue is a missing native setting, fix that and stop.
2. Before accessing exports agree on data minimization, allowed fields, deletion, retention, review access and an independently maintained expected policy. Start with fictional examples. No live writes, model uploads or automatic refunds. Bring read-only order, transaction, approval and version history. Withhold if coverage, identity, currency, status or policy version cannot be established.
3. Pre-register at least 30 closed exceptions per willing team, sampled consecutively with unknowns kept. Blind adjudication by two reviewers. Counterbalance equivalent batches across existing tools + SQL, Vitryc, and a competing replay library where practical. Measure correct order/amount/effect/policy/cutoff separately, unsupported clears, false rejects, unknowns, analyst minutes including setup and exports, and reproducibility by another reviewer. Count contradictory records and every dropped case.
4. **Proposed decision gate, not results:** zero unsupported clears, no lower correct-case coverage, no lost corrections, ≥25% lower median analyst time including amortized integration cost at two teams, and one budget owner willing to fund continuation. Report the counts and uncertainty; a small clean pilot is not safety certification. Stop or narrow if no one will share examples, SQL ties on workflow or data preparation outweighs saved time.
