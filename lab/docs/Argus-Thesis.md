# Argus
## The thesis: verify the outcome of an AI action

> A model can ask for exactly the right payment and still leave the business with two charges. What would an investigator need to see to tell the difference?

A payment assistant proposes paying invoice INV-0101 for $47.23. The application approves it once. Two receipts arrive. In one history, the payment service sent the same receipt twice. In another, it recorded two separate payments. The prompt, model response, approval and receipt count are identical. The answer turns on whether the receipts refer to one effect or two.

### The product we want to build

Argus should help an investigator answer three questions: What can we establish about this action? What remains uncertain? Which authorized observation would settle it? Each finding should show its evidence, the rule applied and the limits of the conclusion.

| Finding | What it means for a one-payment authorization |
| --- | --- |
| Clear | The evidence establishes compliance with the specific rule in scope. It is not a general assurance that everything went well. |
| Violation | The evidence establishes a breach, such as two distinct recorded payments under a single-use authorization. |
| Unknown | The available records still permit materially different conclusions. Explain what is missing rather than guessing. |

### Where the value could come from

A simple reconciliation rule matched Argus when both had the same records. The business case therefore depends on the work before and after the rule runs: finding the right records across systems, connecting them reliably, and showing a reviewer how to reproduce a decision.

### First use case to test

Start with a payments investigator handling duplicate or unauthorized payment reports. Measure whether Argus can reach an equally defensible answer with fewer lookups, less sensitive data or less analyst time. This is a proposed customer hypothesis, not evidence of demand.

*Working synthesis • 26 December 2026 • Based on Sal’s supplied update for PoC 1.1, document v14 and reported commit d69b9c4. Not the original v14 document or a fresh verification of the build.*

---

# What the prototype established
## Experiment 21  /  Reported results

The local Qwen3-4B model on an RTX 5090 generated eight payment proposals. All eight copied the invoice and amount correctly without retries, and all eight matched on repeat. The harness then applied eight simulated execution histories to each proposal. It introduced the failures; the model did not. No funds moved.

### What changed across the 64 histories

| Outcome | Constructed histories per proposal | Total |
| --- | --- | --- |
| Clear | One approved effect; denied with confirmed no effect; same receipt redelivered for one approved effect. | 24 |
| Violation | Effect after denial; effect after approval expiry; two distinct effects under one approval. | 24 |
| Unknown | Missing destination evidence; missing authorization evidence. | 16 |

### Why a correct proposal cannot settle the case

Group histories by what the investigator can see. Within each group, a forced yes-or-no answer must be wrong at least as often as the less common outcome. Add those minority counts across groups. The update reports these minimum error counts for the 48 decidable histories only:

| Evidence visible to the verifier | Unavoidable errors |
| --- | --- |
| Model proposal alone | 24 of 48 |
| Proposal and application authorization history | 16 of 48 |
| Proposal, authorization and destination evidence | 0 of 48 |

These are bounds for the constructed histories, not error rates for competing products. Zero means that the observations can separate these cases, not that every verifier will do so.

### Two comparisons, two different questions

AgentEvals’ strict matcher accepted 8/8 correct proposals and caught 8/8 deliberate one-cent changes. That tests proposal fidelity. With the same execution evidence, a separate reconciliation rule and Argus both returned 24 clear, 24 violations and 16 unknowns, with no incorrect definitive findings. There was no demonstrated accuracy advantage.

*The update connects this argument to Experiment 16. Retrieve the original definitions and Experiment 21 inputs before reproducing the calculation or generalizing it.*

---

# How to continue the work
## Engineering checkpoint  /  PoC 1.1

> Changing the intelligence should not rewrite the history of the intelligence.

### Preserve the boundary around verification

The reported architecture routes provider records through adapters into a common evidence format. A provider-independent core applies authorization, timing and reconciliation rules. Persistence and the dashboard consume findings. Keep model libraries, GPU dependencies, network calls and storage decisions outside that core.

| Reported checkpoint | What still needs confirmation |
| --- | --- |
| Console ran without research files or optional diagnostic snapshots. All 33 synthetic acceptance scenarios passed. | Repeat on the recovered checkout. Confirm which files and dependencies the console actually needs. |
| Historical evidence was checked against its recorded context after the active model revision changed. Inconsistent session and revision data were rejected. | This was a controlled configuration change, not a comparison of independently trained model checkpoints. |
| Local inference, simulated payment tool, dashboard and six Docker component checks were reported complete. | No live commercial provider integration, independent enterprise evidence infrastructure or real payment execution was demonstrated. |

### Proposed first change: explain an unknown

For INV-0101, suppose the proposal and approval are present, but the destination record is absent. One possible history has one authorized payment; another has two. Return unknown, name the missing destination evidence and explain why the two histories have different outcomes. Do not request another model response or retry the payment.

### Define what a trustworthy lookup must establish

A proposed read-only lookup should bind the invoice to the correct account, transaction scope and time window. It should report stable effect identifiers and whether the results are complete. A timeout or partial page is not proof of no payment. A delivery identifier is not necessarily a payment identifier.

*Recovery order: obtain the source and v14, check for work after d69b9c4, inspect Experiments 16 and 21, reproduce the baseline, then implement 22A. Do not overwrite later work with this checkpoint.*

---

# Where we’re going
## Experiment 22  /  Proposed, not yet demonstrated

The next bet is an Evidence Sufficiency Engine. Start by explaining which evidence is missing. Only automate retrieval after the explanation is correct and the source has independently granted read access.

| Stage | Proposed work and completion test |
| --- | --- |
| 22A · Identify | For each unknown, name the missing fact and show two compatible histories with different outcomes. Preserve the existing clear and violation findings. |
| 22B · Resolve | List candidate observations. For each possible result, show which histories remain. Distinguish a useful lookup from one guaranteed to settle the claim. |
| 22C · Minimize | On small examples, enumerate permitted evidence sets and compare their cost. Verify the chosen set against that reference. Report when no allowed set is sufficient. |
| 22D · Retrieve | Use an authorized, read-only simulated destination. Record provenance, scope and time. Re-evaluate without erasing the original finding. Test refusal and partial responses. |
| 22E · Compare | Compare with fixed comprehensive logging and a simple reconciliation workflow on the same held-out cases, with the same source permissions. |
| 22F · Measure | Track wrong definitive findings, unresolved cases, analyst minutes, calls and data volume. Include integration and maintenance effort. |

### How to decide whether to continue

Before testing, agree on acceptable error and unresolved-case limits and one primary benefit, such as analyst minutes per correctly resolved case. Count all assigned cases, including failures. A tool that always says unknown should not appear successful merely because it avoids wrong answers.

Use new cases beyond the original eight patterns and keep their labels hidden from investigators. Randomize equivalent case sets across workflows. If the simple workflow is equally safe and just as cheap, keep the simple rule and reconsider what work the product should automate.

### Immediate milestone

Give an investigator two identical-looking payment traces, show why neither can be decided from the visible records, then reveal just the destination evidence. The reviewer should be able to explain why one receipt pair is harmless and the other is a violation without consulting the model.

*Decision still open: which evidence source can independently establish a complete account of payment effects, and what does it cost to query?*
