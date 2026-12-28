# Buyer evidence appendix

Evidence as of 26 December 2026, from public sources. No buyer was contacted. Not legal advice.

**Product considered:** a lab that links historical AI tool calls to decisions and authoritative business outcomes, such as a payment ledger, then replays past cases against a policy. It does not act on live systems.

## Bottom line

- **The problem is real but mostly vendor-measured.** Several surveys find that many teams cannot fully reconstruct what an agent did. None measures demand for this product.
- **Deployment is behind intent**, especially at mid-size banks.
- **Regulation helps the conversation but does not force a purchase.** No source reviewed requires outcome reconciliation or policy replay for AI agents in general.
- **Best first test: refund and return agents at large US retailers.** Bank payment investigations come second.

## 1. Rollout versus intent

| Source | Deployed now | Intent or limit | Who was counted |
| --- | --- | --- | --- |
| [McKinsey, Aug 2026](https://www.mckinsey.com/~/media/mckinsey/business%20functions/quantumblack/our%20insights/the%20state%20of%20ai/the-state-of-ai-in-2026-on-the-road-to-roi.pdf) | 40% of respondents at companies with $1B+ revenue are scaling agents in at least one function, up from 27% | Flat at 22% in smaller companies | 595 large-company and 1,035 smaller-company respondents, global, May–June 2026 |
| [Gartner, Apr 2026](https://www.gartner.com/en/articles/hype-cycle-for-agentic-ai) | 17% of organizations have deployed agents | More than 60% expect to within two years | CIO survey; the public page gives no sample size |
| [BCG, Oct 2026](https://www.bcg.com/publications/2026/ai-governance-banking-benchmark) | 73% of large banks permit agents in production for select uses | At 88%, agents are 10% or less of the AI portfolio; 8% have a comprehensive agent control framework | 26 systemically important banks, global |
| [Cornerstone, via The Financial Brand, Dec 2026](https://thefinancialbrand.com/news/artificial-intelligence-banking/five-signs-your-institution-is-ready-for-the-next-step-in-ai-adoption-201360) | 7% of banks and 17% of credit unions have invested in or deployed agentic AI | 49% of banks have deployed generative AI | Institutions with $250M–$50B in assets; sample size not shown |

As a broad check, Census found that 24.7% of US employer businesses used AI in any function, and 29.0% expected to within six months ([national file](https://www.census.gov/hfp/btos/downloads/National.xlsx), collected 30 Nov–13 Dec 2026). This measures **any AI, not agents**.

These figures use different definitions. Do not average them or multiply them by a company count.

## 2. Investigation and reconciliation pain

**Reconstruction gaps**

- [Palo Alto Networks](https://www.paloaltonetworks.com/blog/cloud-security/2026-state-of-cloud-security-report-ai-agents-cloud-risk/): 40% cannot fully reconstruct an agent's actions afterward. Survey of 2,800 security staff in 10 countries, focused on cloud and software work.
- [Gravitee](https://www.gravitee.io/state-of-ai-agent-security): 12.5% can "completely" reconstruct an action from 30 days ago, including whose authority was used. Another 46.7% can "to a great extent". Base: 893 US and UK organizations with agents and 250+ employees, October 2026.
- [Nylas](https://www.nylas.com/agentic-ai-report-h2-2026/): 53% say they can produce a full audit log for last week; 31% had to reverse or correct an agent-triggered workflow in the past 90 days. About 1,030 US professionals, 48% from software companies.

**Wrong business actions**

- [Talkdesk](https://www.talkdesk.com/news-and-press/press-releases/2026-holiday-shopping-survey/): 31% of retailers said an AI tool took an incorrect action on a customer account in the past year, such as an improper refund. Among those planning customer-service agents for the holidays, 51% intended to use them for returns, refunds or exchanges. Base: 312 US retail leaders at **AI-using** companies with 50+ employees, September 2026. This is the closest match to the product, but it does not measure frequency, loss or investigation time.
- [PocketOS, April 2026](https://www.theguardian.com/technology/2026/apr/29/claude-ai-deletes-firm-database): after a coding agent deleted its production database, the founder said the company was rebuilding records from Stripe, calendars and emails. This is one founder's account, and tighter access would be the first fix.

**The agent's word is not the outcome**

- A [2026 workshop paper](https://arxiv.org/abs/2606.09863) compared agent claims with database state in 9,876 simulated customer-service runs. Of 1,730 failures, 36% were claimed as successes, or roughly 6% of all runs (our calculation). This supports the product's logic but is not a production error rate.

**Existing payment investigations**

- [Swift, 2025](https://www.swift.com/sites/default/files/files/its-time-to-transform-exceptions-and-investigations-april2025.pdf): about 1–3% of payments lead to enquiries, with 5–10 manual touchpoints in an average case. Swift sells a case-management service, and the study is not about AI agents.

## 3. Customer population anchors

**US banks.** The FDIC counted [4,205 insured institutions](https://www.fdic.gov/quarterly-banking-profile/quarterly-banking-profile-third-quarter-2026.pdf) in Q3 2026, down 4.0% in a year. Only **157** had more than $10B in assets (124 + 16 + 17). These are charters, not parent companies or buyers. Credit unions are excluded.

**US online retail.** Census counted 53,556 electronic shopping and mail-order firms in 2022, of which **440** had 500+ employees ([Census file](https://www2.census.gov/programs-surveys/susb/tables/2022/us_state_naics_detailedsizes_2022.txt), NAICS 454110; our subtraction). It omits store-based retailers that also sell online.

Online sales were [$347.3B in Q3 2026](https://www.census.gov/retail/ecommerce.html), 17.9% of retail sales. That is **not a market size for this product**. Happy Returns, a returns vendor, puts the 2026 online return rate at [18%](https://www.supplychain247.com/article/holiday-returns-fraud-happy-returns-2026).

## 4. Regulatory and standards drivers

| Driver | What the text says | Limits |
| --- | --- | --- |
| **EU AI Act** | High-risk systems must ["technically allow for the automatic recording of events (logs)"](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-12). Deployers must keep logs under their control for [at least six months](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-26), unless other law provides otherwise. | High-risk systems only. [Annex III](https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-3) includes personal credit scoring, excludes financial-fraud detection from that item, and does not name refunds or payments. Dates moved to [2 Dec 2027 for Annex III and 2 Aug 2028 for Annex I](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-113). Logging is not outcome reconciliation. |
| **US bank model-risk guidance** | [SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602.pdf) (17 Apr 2026) describes comparing model outputs "to corresponding real-world outcomes". | It puts generative and agentic AI **outside its scope**, is aimed mainly at banks above $30B, and is not enforceable. The agencies [plan a request for information](https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-13.html) covering AI agents. We found no evidence it has been published. |
| **US Regulation E** | Institutions must decide consumer transfer errors within [10 business days](https://www.ecfr.gov/current/title-12/chapter-X/part-1005/subpart-A/section-1005.11), or generally up to 45 days with provisional credit. On request, they must provide the documents relied on. | Applies regardless of AI. Covers consumer electronic transfers at financial institutions, not ordinary merchant refunds or business payments. Exceptions change the deadlines. |

**Watch, but do not sell as mandates:**

- Reuters reported in October that US bank regulators are asking whether banks can track and audit agent decisions. Sources called it information gathering. We read [a secondary account](https://www.legaltechdaily.com/2026/10/us-bank-regulators-ask-whether-lenders-can-stop-their-ai-agents/), not the original.
- [FINRA](https://www.finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai) says brokerages "may wish to consider" how to track agent actions and decisions.
- The AI logging standard ISO/IEC 24970 was [approved in Europe on 24 November](https://standards.cencenelec.eu/ords/f?cs=11492185C74B08825BC0990EEEF862587&p=205:110:::::FSP_PROJECT,FSP_LANG_ID:78565,25), but the record says no Official Journal citation is expected. Do not sell it as a route to AI Act compliance.

## 5. Evidence against the thesis

- **Buyers may build it.** In a [Grafana survey](https://grafana.com/analyst-reports/executive-survey/) of 300 technology leaders, 45% had assembled AI monitoring from open-source tools, 30% built it in-house and 25% used a purpose-built paid product. McKinsey found 32% had skipped a software purchase because coding agents let them build instead.
- **Budgets may not follow pain.** [Futurum](https://futurumgroup.com/wp-content/uploads/2026/10/Observability_-AI-Is-Eating-the-Budget-That-Keeps-AI-Safe_AIOVRMA202610.pdf) found that 75% of 839 decision makers had a production incident involving AI, but only 19% planned to raise observability spending by more than 15%.
- **Human approval limits exposure.** In the Nylas survey, only 7.5% let agents act without approval.
- **Prevention may win the budget.** Buyers may prefer live blocking to a historical tool. This is our inference.
- **Many teams may find logs good enough.** Gravitee's top two answers total 59%.

## 6. What this means for the beachhead

**Start with refund and return agents at large US retailers.** The action is discrete, the intended policy is usually written, and the result can be checked in order and payment records. The most direct survey evidence of wrong business actions is here. The weakness is urgency: we found no regulatory deadline.

**Keep bank payment investigations second.** Investigation duties and manual work already exist, but agent deployment is thin below the largest banks. We also expect slower security review, which is our judgment. If pursued, start among the 157 larger institutions.

**Do not lead with EU AI Act compliance.** The high-risk dates are 11 to 19 months away, and refunds may be out of scope.

Before committing, ask 8–10 qualified teams for evidence of:

1. An agent that can change a refund, order or payment today.
2. A recent disputed case, with hours spent and systems checked.
3. Permission to export historical logs **and** authoritative outcomes.
4. A named budget owner who would pay for historical review without live blocking.

If most fail items 1 or 3, change the segment. If they pass those but fail item 4, the product is probably a feature or a service.

## 7. Method and limits

- We preferred primary pages. The Cornerstone, Happy Returns and Reuters figures come from secondary coverage.
- Palo Alto, Gravitee, Nylas, Talkdesk, Grafana, Swift and Happy Returns sell related products. Their surveys are self-reported and may overstate the problem. Definitions of "agent" and "incident" vary.
- We found no independent figure for hours per AI-agent investigation, loss per incident, willingness to pay or demand for historical policy replay. **These are the main gaps, and interviews must fill them.**
- The evidence does not support an observed market value. The decision memo gives assumption-based scenarios only.
