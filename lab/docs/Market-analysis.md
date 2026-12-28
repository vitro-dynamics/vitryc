# Vitryc · Market and investment decision

26 December 2026 | Independent Python lab 0.5.0 | Internal analysis, US-first | USD

**Recommendation: fund a bounded pilot, not a platform launch.** Test a read-only case file for disputed agent-issued refunds at high-volume retailers. The useful question is not “what did the bot say?” It is “which refund was authorized, which one reached the processor, and which records could the investigator actually see when the case was closed?”

## 1. Decision and value

A representative sees a customer complaint and an assistant transcript saying “refunded.” The order tool logged a request, a support agent later approved an exception, and the processor now shows a different amount. Looking at today's database can make the original closeout look justified when the approval was actually absent at the time. A good investigation can explain the discrepancy without rerunning the action. It can also conclude that a record is missing rather than accuse an employee or issue a duplicate refund.

**What to sell first:** a reproducible case file showing the execution path, policy in force, destination evidence, the record available at closeout, corrections since then and the exact gaps. The output should attach to a support ticket or finance review. Sell to the owner of the exception queue, not as a replacement for the tracing platform or general ledger. The value hypothesis is reduced review time, fewer reopens and a defensible explanation of changes. None of those savings has been measured in production.

**What is actually built:** a local synthetic lab. It can import normalized JSON, bind recorded policy definitions to events, replay earlier knowledge, retain explicit versions in SQLite, distinguish necessary and contextual dependencies, and independently evaluate authority chains. Its separate finite planner can suggest low-cost permitted reads. It cannot independently acquire or authenticate business evidence, automatically join raw vendor records, certify completeness, establish real-world cause or prevent a live transaction. The planner and historical graph are not an integrated retrieval service.

**Investment logic:** early adoption and wrong actions provide a plausible need. However, low-priced substitutes and direct new entrants undermine the case for a standalone category. Commit to a second round only if a real case owner supplies both sides of a disputed transaction and pays for a measured workflow improvement. A viable fallback is a reconciliation add-on or implementation service.

### Read the evidence correctly

[Talkdesk's 2026 US survey](https://www.talkdesk.com/news-and-press/press-releases/2026-holiday-shopping-survey/) found 31% of 312 retail leaders at AI-using firms reported an incorrect AI account action in the prior year. It did **not** find 31% of transactions were wrong, or that all were refunds. [Grafana](https://grafana.com/analyst-reports/executive-survey/) reports 45% assembled AI monitoring with open-source projects and 30% built it internally. These vendor surveys are directional; neither establishes an addressable budget. No customers were interviewed for this report.

## 2. Buyer, problem and route to market

| Segment | Buyer and budget | Trigger and first use | Decision |
| --- | --- | --- | --- |
| Large online and omnichannel merchants | VP support operations or financial operations; payments lead as champion | Refund bot goes live, unexplained adjustments, a repeated complaint or a finance escalation. Investigate exceptions after execution. | **First.** Obtain support, order, approval and processor exports. Reject low-volume prospects. |
| Commerce platforms and support automation vendors | Product GM or strategic integrations lead | A merchant asks for proof of what an installed agent changed. Embed an evidence view across many customers. | Distribution option after two repeatable implementations. Platform can also copy it. |
| Banks and payment processors | Payments investigations, operational risk, internal audit | Payment dispute, orchestration migration or third-party agent review | Second. Stronger investigation duty but slower data access, vendor onboarding and model-risk review. |
| Enterprise shared services | Procurement operations, finance controls | Delegated purchases, supplier changes and duplicate disbursements | Next adjacent workflow if the same joins and policy primitives transfer. Competes with ERP and process mining. |
| General agent developers | Platform engineering | Debugging traces and prompt quality | Do not lead here. Mature developer tooling and low per-trace prices. |

**Qualification:** require a workflow with write authority, a recurring queue of disputed outcomes, reliable correlation IDs, read access to two independently administered systems and a named budget owner. Screen for at least 700 eligible reviews per month under the example economics below, or a documented alternative benefit. A single provider, clean dashboard and low exception volume are disqualifiers.

**Pilot offer:** one policy, one queue, one system of record and one processor. Begin with pseudonymized exports in a customer-controlled environment. No write credentials. Include installation time, mapping exceptions, coverage checks and a line-by-line comparison with the current workflow. Deliver a case packet and an implementation cost estimate. Test a fixed $5k–$10k design engagement credited toward a subscription, not an assertion of existing willingness to pay.

**Sale and retention:** champion in payments operations, economic owner in support or finance, reviewers in security, privacy, data engineering and legal. Obtain a sample case before proposing connectors. Land with retrospective review, expand to a second action only after repeated use. Measure eligible cases, completion rate, repeat use and deployment hours per workflow. Do not charge by number of violations: that creates the wrong incentive.

## 3. How large could the opportunity be?

**There is no defensible global TAM in the available evidence.** Agent adoption, gross e-commerce volume, total fraud loss and observability spend do not measure demand for retrospective case reconstruction. The following estimates are transparent scale checks, not forecasts. Customer counts, annual contract values (ACV) and conversion assumptions must be replaced with field evidence.

The [US Census 2022 SUSB file](https://www2.census.gov/programs-surveys/susb/tables/2022/us_state_naics_detailedsizes_2022.txt) reports 53,556 firms in NAICS 454110 and 53,116 below 500 employees, leaving **440** in the larger cohort. Filter STATE 00, use FIRM, subtract ENTRSIZE 37 from 01. These are historical enterprises in a narrow industry definition, not a list of current users. It excludes many store-based merchants. At a hypothetical $24k ACV, selling to every firm in that cohort would be $10.56M annually. This is a ceiling for that particular list at that price, **not** US TAM.

| Illustrative scenario | Qualifying share of 440 | Qualified firms | ACV | Qualified pool | Attainable accounts assumed | Annual recurring revenue |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 5% | 22 | $12k | $264k | 2 | $24k |
| Base | 15% | 66 | $24k | $1.584M | 8 | $192k |
| High | 30% | 132 | $48k | $6.336M | 20 | $960k |

Qualifying shares are chosen for sensitivity, **not** derived from adoption surveys. Attainable counts are assumptions, not actual pipeline or expected wins by a date. Eight wins at a hypothetical 25% qualified close rate require 32 real opportunities, nearly half the base pool. That is a difficult direct-sales motion. The higher price also demands higher case volume or a second independently measured benefit.

For scale, [FDIC Q3 2026](https://www.fdic.gov/quarterly-banking-profile/quarterly-banking-profile-third-quarter-2026.pdf) lists 4,205 insured institutions; the three asset buckets above $10B sum to 157. Even a hypothetical 10 bank accounts at $100k ACV is $1M, not evidence of adoption. Do not add this to retail as if buyers, integrations and sales cycles were interchangeable.

**Strategic implication:** $10M in recurring revenue at $24k ACV needs 417 customers. That nearly exhausts the entire narrow US retail anchor before qualification. A larger business requires a platform channel, multi-workflow expansion, different geographies or substantially higher proved contract value. Case productivity alone may support a useful small product rather than a large independent company.

## 4. Pricing, ROI and break-even

Count **eligible investigations**, not agent calls. Let V be monthly cases, M net minutes saved per case including rework, H loaded hourly labor cost, F first-year integration and internal support, and P annual license price.

**First-year net benefit = 12 × V × M × H / 60 − F − P.** Time released is capacity, not cash unless overtime, staffing or throughput changes. The model assigns no value to avoided fraud, fines, reduced reputation risk or prevented losses. It assumes the same or better safety and resolution.

Assume H = $65, P = $24,000 and F = 80 engineering hours at $110 = $8,800. Include recurring source, support and retention charges in F before quoting. If a manual case takes 12 minutes, a 30% reduction means M = 3.6 minutes. Each monthly case then contributes $46.80 per year.

| Monthly cases | Net minutes saved | Annual capacity value | First-year net | Interpretation |
| ---: | ---: | ---: | ---: | --- |
| 200 | 2.0 | $5,200 | −$27,600 | Do not sell at this price. |
| 750 | 3.6 | $35,100 | $2,300 | Thin margin; one integration overrun can erase it. |
| 1,500 | 5.0 | $97,500 | $64,700 | Attractive if the time can be redeployed. |

Break-even in the base scenario is **701 cases/month**. At 750 cases the maximum first-year license at zero net benefit is $26,300. To give the buyer 2× gross value relative to all first-year cost, that falls to **$8,750**. A $24k contract at the same savings rate needs about 1,402 monthly cases for 2×. Doubling setup to 160 hours turns the base net benefit into −$6,500. A trial should distinguish recurring software economics from integration services.

Seller-side sensitivity: at $24k ACV and an illustrative 75% gross margin before sales, annual gross contribution is $18k. A $12k acquisition cost would take eight months to recover; another $6k of unbilled onboarding adds four months. These are explicit assumptions, not measured margins. Track labor for every connector, source-version update and disputed match.

## 5. Competitive position and product boundary

**Generic agent verification is not white space.** [Weaveframe](https://www.weaveframe.ai/independent-agentic-assurance-white-paper) describes comparing a run against its historical mandate, incomplete evidence and external business state. [Audon](https://audon.ai/docs/action-control/audit) specifically audits Stripe and Shopify refunds. [Auditail](https://auditail.io/docs/guides/settlement-and-evidence/) documents authorization-to-settlement reconciliation. [AMEP](https://datatracker.ietf.org/doc/html/draft-stafordtituss-agentic-mandate-evidence) describes three-valued mandate verification in an individual Internet-Draft. A finding of unknown is not a moat. [Briefcase AI](https://docs.briefcaseai.org/features/bitemporal-storage) explicitly documents two-time storage. See the competitive appendix for primary links and pricing.

### What replay means

- [OpenTelemetry](https://opentelemetry.io/docs/specs/otel/trace/data-model) records spans and links. Use those IDs as leads. A span does not prove processor settlement. [Temporal](https://docs.temporal.io/encyclopedia/event-history/event-history-typescript) already preserves workflow histories for durable execution.
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/use-time-travel) can resume or fork execution; subsequent model and API calls can run again. Vitryc instead recalculates a finding over supplied observations. It is not a workflow engine or a time machine for missing logs.
- [Stripe](https://docs.stripe.com/refunds) distinguishes pending and failed refunds; its [webhook documentation](https://docs.stripe.com/webhooks) warns about duplicate and out-of-order events. A connector must preserve source IDs, retries, coverage, event and observation times, approval versions and independent read-back. These business semantics matter more than generating another trace chart.

### Build, buy or partner

The first competitor is a skilled analyst using existing reconciliation, a well-indexed event table and a relevance-aware checklist. Next compare Audon on refund cases and a build using OpenTelemetry, a two-clock database, explicit policy rules and processor exports. Test equal inputs, permissions and retention. Do not benchmark an integrated product against an intentionally incomplete trace viewer.

Potential durable assets are validated mappings, coverage tests, customer-approved reference cases and repeatable deployment. The current lab has none at production scale. Partner for traces, payment settlement and identity; build the read-only investigation workflow and maintain evidence-quality tests. If a merchant only needs duplicate detection or an approval gateway, recommend an existing product.

## 6. Ninety-day validation plan

| Period | Action | Decision gate, proposed before data collection |
| --- | --- | --- |
| Days 1–20 | Interview 8–10 qualified teams. Ask for the last disputed action, resolution path, current tools, volume, active minutes, repeated work, budget and blocked data. | At least three offer usable dual-source samples and two name an economic owner. Otherwise narrow or change segment. |
| Days 21–45 | Run a paid or explicitly priced offline pilot. Normalize historical exports from two teams. Include redelivery, partial pages, late approvals, reversals and unrelated actions. | Stable linking independent of time proximity; measurable coverage and refusal. If the buyer cannot supply proof of outcomes, return an evidence-gap report rather than a verdict. |
| Days 46–75 | Freeze labels with a second reviewer. Randomize matched cases between current workflow, skip-aware checklist and assisted review. Use at least 100 distinct cases across teams as a feasibility pilot; count setup, reopens, missing and abandoned cases. | Primary: ≥25% reduction in active minutes per assigned case, including amortized setup and rework. No increase in observed wrong clears, wrong violations or unresolved share. Report paired uncertainty, case mix and every disagreement. |
| Days 76–90 | Re-price from measured volume, repeatability and contribution. Ask for a paid continuation or integration agreement. | Two paid continuations, defensible buyer payback and reusable mapping before widening scope. Otherwise offer as a service, integrate into a partner or stop. |

A hundred clean trials would not establish rare-event safety: even zero observed errors in 100 independent trials leaves a one-sided 95% upper bound of about 3% under a binomial model. Do not certify autonomous operation from a pilot. No live write access should be needed.

### Deployment requirements before any customer use

A real deployment needs source authentication, permissions checked at read time, tenant isolation, data minimization, retention/deletion controls, tamper-evident audit history, access logs, policy provenance, reproducible rule execution and independent review of adverse findings. The local SQLite archive is plaintext and mutable by the machine owner. Do not put customer records into this build. Logging obligations vary by use case; no reviewed source mandates buying Vitryc. Regulatory scope and survey caveats are detailed in the buyer appendix.

**Recommendation:** keep testing the narrow investigation workflow. The deciding evidence is whether customers can reproduce disputed outcomes faster and more safely than with the tools they already own, at a price that covers integration. That evidence is still missing.

## Source appendices

- [Buyer evidence, adoption, regulation and sample limitations](Buyer-evidence.md)
- [Competitors, substitutes, pricing and falsification tests](Competitive-landscape.md)
- [Technical implementation and Phase V findings](Phase-V.md)
