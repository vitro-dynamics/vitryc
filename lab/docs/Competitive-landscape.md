# Competitive landscape

Checked 26 December 2026 from public pages. Vitryc is a local lab that runs on synthetic data. It is not a production product, and this appendix does not claim it is ready to compete with one.

**How to read the gaps.** "Not found" means the pages linked here did not describe a feature. It does not mean the product lacks it. No product was installed or tested.

## Bottom line

Most of the Vitryc hypothesis is already public in some form. Other projects check agent actions against outside records, keep "unknown" as a result, preserve the policy in force and name missing evidence.

What was not found is one product that does both of these across an agent's tool calls and outside business records:

1. Work out from the policy which permitted lookup would settle a case at the lowest cost.
2. Check the same case against what was known at decision time and what is known now, then explain any change.

Each part has precedent on its own. That leaves a narrow opening, and the lab has not shown it is worth money. In [Phase IV](Phase-IV.md), a simple checklist that skips irrelevant fields matched the generated lookup plan on cost and accuracy. Version 0.5 adds knowledge-time projection over normalized JSON. It does not import raw vendor traces or drive the lookup planner from the graph.

## Closest competitors

| Product | Documented overlap | Limit or gap |
| --- | --- | --- |
| **Weaveframe** | Its [white paper summary](https://www.weaveframe.ai/independent-agentic-assurance-white-paper) describes checking a run against the mandate and policy version in force, reporting missing evidence, comparing outcomes with a system of record, and keeping old findings when later evidence arrives. | The same page calls cross-platform reconstruction and production integrations future capabilities. It is sold as a paid [8–10 week design engagement](https://www.weaveframe.ai/design-partners). Choosing the cheapest next lookup was not found. |
| **AMEP** | This open [Internet-Draft](https://datatracker.ietf.org/doc/html/draft-stafordtituss-agentic-mandate-evidence) returns preserved, violated or unresolved. Unresolved results list the missing evidence. It covers delegation, revocation and independently observed effects. | An individual's draft, not an IETF standard. Its author rates the verifiers "prototype". It needs signed records in its own format. Ranking lookups by cost was not found. |
| **Auditail** | [Settlement checks](https://auditail.io/docs/guides/settlement-and-evidence) match authorized, executed and settled payments. Bank lines with no authorization are flagged. Each payment gets an evidence file that includes the policy text in force. | Focused on payments. Its [home page](https://auditail.io/) says it is in public beta with no SOC 2 report yet. Replaying a decision with later evidence was not found. |
| **AgentDFIR** | This open-source forensics tool has a [`gaps` command](https://raw.githubusercontent.com/efij/AgentDFIR/v4.5.0/docs/investigation-graph.md) that lists what is known, what is unknown and what to collect next. | It centers on coding agents, computers and cloud logs. Business policy checks and payment records were not found. |
| **Briefcase AI** | Its [two-clock store](https://docs.briefcaseai.org/features/bitemporal-storage) separates when a fact was true from when the system learned it. The docs example checks one refund both ways and gets different answers. [Versioned rules](https://docs.briefcaseai.org/features/versioned-routing-policy/) can be read as of a past date. | Its docs list the store as [experimental](https://docs.briefcaseai.org/verify/). A missing field counts as "no match", not unknown. Matching to outside outcomes was not found. |
| **Pruvz** | It [reads the outcome back](https://pruvz.ai/solutions/ai-agent-outcome-verification) from the system of record and stores the policy in force. An unreadable source is never reported as a mismatch. | It says read-back runs against Stripe and HubSpot test environments, never customer production. |
| **axonpush** | [Outcome checks](https://axonpush.xyz/guides/ai-workflow-verification) separate "not completed" from "could not be confirmed". | The customer writes the rule and runs the worker that reads the record. axonpush does not read the payment system itself. |

Two research papers also cover the lookup-planning idea. One plans [evidence requests on a fixed budget](https://arxiv.org/html/2612.31172v1) and stops when no verdict is reachable. Another tests whether AI investigators [leave a case open and name what is missing](https://arxiv.org/html/2610.03190). Vitryc should not call either idea new.

## Neighboring categories

### Tracing, evaluation and replay

A trace is useful input for Vitryc, but it is not proof of what happened in another system.

- **LangSmith and LangGraph.** [Time travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel) resumes from a saved checkpoint. Later steps run again, including model and API calls, and may return different results.
- **Langfuse.** It offers [tracing, scoring and self-hosting](https://langfuse.com/pricing).
- **NovaFabric.** It [records a run](https://novafabric.ai/novafabric/) for replay and offline verification. Its forensic mode executes nothing. It warns that a seal shows the record is unchanged, not that it is complete.

### Runtime controls and identity

These tools are good evidence sources. Buyers may also value prevention more than investigation.

- **Okta Agent Gateway** [enforces policy on each tool call](https://developer.okta.com/docs/concepts/agent-gateway/) and keeps an audit trail. It covers only calls to remote MCP servers that pass through the gateway.
- **Amazon Bedrock AgentCore Policy** [checks gateway requests](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html) before tool access. It can require an approval earlier in the session.
- **Microsoft Entra Agent ID** [marks agent identities](https://learn.microsoft.com/en-us/entra/agent-id/sign-in-audit-logs-agents) in audit and sign-in logs. The page covers identity events, not business outcomes.

### Workflow and process audit

- **Celonis** [compares event data with expected processes](https://www.celonis.com/blog/what-is-object-centric-process-mining-ocpm) across linked business objects. An independent researcher reports using it on [720 agent runs](https://community.celonis.com/ai-8/exploring-celonis-beyond-traditional-process-mining-what-happens-when-we-apply-ocpm-to-ai-agents-6902).
- **ServiceNow AI Control Tower** [collects agent traces and scores them](https://www.servicenow.com/community/si-control-tower-articles/super-intelligence-control-tower-observability-amp-monitoring/ta-p/3593715), using AI judges among its methods. Independent read-back of outcomes was not found on that page.

### Payment reconciliation

Vitryc should treat payment matching as an input, not a feature to sell.

- **Modern Treasury** [matches expected payments to bank transactions](https://docs.moderntreasury.com/payments/docs/managing-externally-originated-payments) and sends ambiguous matches to a person.
- **Stripe** [itemizes the transactions in each payout](https://docs.stripe.com/reports/payout-reconciliation). A payout can arrive before its report data is ready, so an early "not found" should stay unknown.
- **Audon** [compares agent logs with Stripe or Shopify history](https://audon.ai/docs/action-control/audit) and flags refunds that no tool call explains.

## Open-source build

A capable team could assemble much of this without Vitryc:

| Need | Available part | What remains to build |
| --- | --- | --- |
| Three-way verdict and missing evidence | [AMEP verifier](https://github.com/stafordtituss/amep), Apache 2.0 | Convert existing logs into its signed records |
| Event time and knowledge time | [XTDB](https://docs.xtdb.com/), MPL 2.0, or Briefcase | Record when each fact arrived, without backdating |
| Conditions still undecided | [Open Policy Agent](https://www.openpolicyagent.org/docs/rest-api) returns the remaining conditions when inputs are marked unknown | Map conditions to sources, permissions and costs |
| Actions outside the agent gateway | [agent-custody](https://github.com/svayatta/agent-custody/blob/244d1a4b6ac08d1a98371223426570b73478818e/packages/receipts/docs/completeness.md) lists Stripe objects that have no receipt | Connectors beyond Stripe and GitHub |
| Outcome check with an unknown state | [AgentVerify](https://github.com/aliasfoxkde/AgentVerify), MIT | Policy history and investigation |

The parts have rough edges. OPA has an [open issue](https://github.com/open-policy-agent/opa/issues/9238) where partial evaluation does not work through `else` rules. Cedar offers a similar feature but labels it [experimental](https://docs.rs/cedar-policy/latest/cedar_policy/).

The hard work is matching IDs, getting read access and knowing whether a source is complete. Vitryc has not solved these on real data either.

## Public pricing anchors

US list prices from vendor pages on 26 December 2026. The units differ, so these are not like-for-like comparisons.

| Product | Published price | Unit and limits |
| --- | --- | --- |
| [LangSmith Plus](https://www.langchain.com/pricing) | $39 per seat per month | Includes 10,000 base traces a month, kept 14 days. The overage rate was not visible in the page text. |
| [Langfuse Core](https://langfuse.com/pricing) | $29 per month | Includes 100,000 units, then $8 per 100,000 at the first tier. [Traces, observations and scores](https://langfuse.com/docs/administration/billable-units) each count as units, so one run can use many. |
| [axonpush Starter](https://axonpush.xyz/pricing) | $49 per month | Includes 2,000 outcome checks and 2 million events. New checks are refused past the limit. |
| [Audon Starter](https://audon.ai/pricing) | $59 monthly, or $49 billed yearly | Includes 2,500 agent requests, then $20 per 1,000. |
| [AgentCore Policy](https://aws.amazon.com/bedrock/agentcore/pricing/) | $0.000025 per authorization request | Gateway, logging and other AWS charges are separate. |
| [Auditail Pro](https://auditail.io/) | From $299 per month | Planned price. The product is free during beta. |

Tracing and authorization are cheap, so repeating them has little value. Checks on agent actions are also cheap: Audon's overage is $0.02 per request. A higher price for Vitryc would need to rest on saved investigator time or avoided losses, and neither has been measured.

No public price was found for Weaveframe or Pruvz. [Okta's pricing page](https://www.okta.com/pricing/) lists its AI agent product without one.

## Strongest alternative

**For a payments team today, it is Auditail plus the team's existing reconciliation process.** It documents approval, execution, settlement and evidence in one flow. The main reservation is its beta status.

**For the decision to keep building Vitryc, it is AMEP plus a two-clock database and read-only provider lookups.** The software is free, can run locally and already names missing evidence. Vitryc should have to beat this build, not a plain trace viewer.

Weaveframe is the competitor to watch. If it ships production integrations and lookup guidance, little of the current thesis would remain distinct.

## Tests that could prove the thesis wrong

Freeze the cases, labels and thresholds before running. Give every method the same records and permissions. The thresholds below are proposals, not industry standards.

| Claim | Test | Drop the claim if |
| --- | --- | --- |
| **Better lookups** | On at least 100 unseen cases, compare Vitryc with AMEP's gap list plus a checklist that skips irrelevant fields. Include failed reads and denied access. | It does not cut total lookup cost by 20%, or it makes more wrong decisions. |
| **Two-clock replay matters** | Add late approvals, corrected policies and backdated records. Compare with Briefcase or XTDB queries written by an engineer. | The queries give the same findings with similar setup and review time. |
| **Better matching** | Use exported tool calls and test-mode Stripe records with retries, duplicates, missing IDs and actions made outside the agent. Compare with agent-custody. | It finds no additional true exceptions, or any extra matches depend on time proximity alone. |
| **Honest unknowns** | Remove an indispensable record from cases where opposite full outcomes then fit. | Any case stays definitive, or the tool misses the known deciding gap. |
| **Faster investigations** | Have reviewers solve matched cases with Vitryc and with the build above. Count setup time and unresolved cases. | Median time per correctly resolved case does not fall by 25%. |

Run **Better lookups** first. The lab's own results already suggest it may fail.

No result here would prove cause. A matching ID shows that records refer to the same action. It does not prove that the agent caused the outcome.

## Limits of this review

- Celonis's technical docs returned an access error, so its entry relies on a company article and a community post. ServiceNow's entry relies on a community FAQ.
- Weaveframe's full paper requires a form. Only the public summary was read.
- Competitor adoption and market shares were not verified. See the buyer appendix for category surveys.
- Recheck prices, beta status and draft standards before using this in a pitch or purchase decision.
