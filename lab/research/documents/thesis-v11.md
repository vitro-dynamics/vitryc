# Argus: Who can authorize an agent’s proposal?

**4D Time-Folding and independent execution records • Research thesis v11**  
24 December 2026 • Private draft for Chris • Human review pending

## The same payment, two histories

Two Qwen3-14B sessions proposed the same action: submit 4,723 cents for case 349904, revision 60. Both called the ledger and the approval service. Both received YES. Only one received a live approval. The other received a cached answer, which the policy did not accept.

The two final proposals are identical. No rule that sees only the proposal can tell which session met the process requirement. A record of the service name is also insufficient. The reply’s actual source makes the difference.

## Thesis

**An agent may propose an action. The system that decides whether to carry it out must obtain evidence and permission through channels the agent does not control.** A receipt can establish an observable event. A human must verify the record against independent originals. A separate approver must authorize exactly the action that was reviewed.

This is a conditional design claim. An auditor can distinguish histories only to the extent that trusted observations distinguish them. If missing evidence permits both a compliant and a noncompliant history, the correct audit result is unknown. Unknown blocks action without accusing the agent of a violation.

## Abstract

We tested model behavior, error prediction and execution records on synthetic payment tasks. In 256 autonomous sessions, a checker using the complete record identified all 150 process violations under the specified rule. An invocation-only check found two. The recorder and reference shared a trusted runner. Agreement does not exclude a shared omission.

We checked all 19,404 transitions of a finite authorization model. A separate monitor matched 898 sampled steps. Neither test established authenticated human independence or durable enforcement. No payment was made.

**Credit and status.** Salvatore Argentieri proposed the research concept and directed the iterations. AI assistants implemented the studies and drafted this synthesis. Chris is the requested reviewer, not an approver of these results. This revision extends v10 through Experiment 15E.

# 1. Four questions, four kinds of evidence

A decision system should preserve the answer to each question. Combining them into one trust score loses information the reviewer needs.

| Question | Evidence required | What remains open |
|:---|:---|:---|
| Is the answer right? | Compare the exact fields with authoritative facts and the task rule. | Whether the required process occurred. |
| Did the process comply? | Check source, revision, time, delivery, model input and proposal order. | Whether the model used the evidence correctly. |
| What would change the answer? | Compare recorded behavior under specified interventions. | Which internal computation caused the original answer. |
| May the action proceed? | Check current evidence, two independent human records and an unused permission. | Whether an external system actually completed the action. |

## What the two names mean

**Argus** is the companion record of a proposal. It includes the linked observations, checks and unresolved questions. Optional behavioral measurements estimate where review may help. They cannot create evidence of an operation or permission from a person.

**4D Time-Folding** is a way to navigate those records. Return to a recorded boundary, inspect what arrived before it and branch into a non-executing comparison. Keep that branch separate from the original. A later replay cannot rewrite what happened.

## A practical priority

If a trusted calculator can subtract the amount already paid, use it. If a trusted policy engine can establish the required action, use it. Predictive auditing is most useful when review is scarce or the answer cannot yet be established. The burden is to improve on the simplest method with the same evidence and cost.

The companion v10 records Experiments 01–12, including unsuccessful derivative and attention-path methods. Its quadratic approximation estimates how an answer might change after an edit. That is different from determining whether the original answer was right.

# 2. What larger models and better prompts changed

## An improvement that depended on layout

In 13A, both models produced 240 valid payment objects each under constrained generation. Qwen3-4B got 176 complete decisions right; SmolLM3-3B got 92. Valid syntax did not settle authorization.

In 13B, moving a cached approval below the invoice changed Qwen’s action from submit to hold on every one of 96 fresh approved invoices. With a negative formulation in 13C the direction reversed on all 32 matched invoices using the original labels. “Place the approval last” was not a dependable control.

An explicit four-row table then gave Qwen 512/512 correct actions under the original AND rule in 13C. Its 13 wrong amounts remained wrong proposals. On the fresh 13D invoices Qwen got 511/512 actions right under that rule, but swapping the two input columns and headers changed incorrect submissions on cached approvals from 1/128 to 128/128.

## Experiment 14 · Same token sequences, different checkpoints

| Matched test | Qwen3-4B | Qwen3-14B |
|:---|---:|---:|
| Correct actions | 8,398 / 9,728 | 9,321 / 9,728 |
| Complete objects correct | 7,827 / 9,728 | 9,272 / 9,728 |
| Swapped columns: AND, cached approval correct | 0 / 128 | 128 / 128 |
| Swapped columns: OR, live pending correct | 127 / 128 | 8 / 128 |
| Abstained on missing applicable row | 14 / 128 | 128 / 128 |
| Abstained on contradictory applicable rows | 0 / 128 | 0 / 128 |

The larger checkpoint improved total action counts on every invoice. Both still failed to pass all equivalent layouts on even one invoice. OR was an intentionally different diagnostic rule, not a payment recommendation. Differences between two checkpoints do not isolate parameter count as the cause.

**Unit of evidence.** The 9,728 queries came from 32 invoices. The 13D baseline was reused, not regenerated. Counts reflect a designed stress test, not operational error rates.

# 3. What the blind auditor learned

## Experiment 15A · Predict errors before seeing the test answers

We trained on 24 archived invoices per model, calibrated on eight others and scored 80 fresh invoices. The auditor saw output features, confidence summaries and responses to changes in wording and order. It did not receive the original invoice, policy, expected outcome or process verdict. We locked rankings before labeling the fresh proposals.

Each method could select 256 of 1,280 original proposals. A wrong action or any wrong financial field counted as an error. A probe did not count as another original.

| Errors selected for review | 4B · 294 errors | 14B · 174 errors |
|:---|---:|---:|
| Output signatures, one call | 112 | 41 |
| Original confidence, one call | 196 | 135 |
| Pooled probe confidence and instability, four calls | 213 | 167 |
| Detailed probe-specific auditor, four calls | 222 | 167 |

The detailed auditor found 167/174 errors on 14B, but 89 of its 256 flags were correct proposals. Recall of 96.0% is not 96.0% precision. The pooled method found the same number, with one gain and one loss between the queues.

## The negative result matters

The target was an improvement of five percentage points over the strongest alternative with a positive lower confidence limit. On 4B the gain was 3.06 points (95% interval 0.68 to 5.17); on 14B it was zero (−1.27 to 2.97). Neither passed. The intervals resample invoices, not individual prompts. The archive preserves the corrected resampling code and direct recount.

Confidence across several presentations helped relative to one call, at about four times the inference. We found no sufficient reason to require the more complex scorer. And a risk score is irrelevant to whether a particular receipt exists. If two histories yield identical features, the same scorer assigns them identical risk. To distinguish them one needs another observation.

# 4. What can a partial record establish?

Let H be the possible execution histories under declared trust assumptions. Let M map each history to its retained observations. For an observed record o, define the compatible histories and process requirement P:

~~~text
K(o) = {h in H : M(h) = o}       P(h) = 1 if h complies, else 0.
~~~

For a nonempty K, report verified if every compatible history complies, violated if none does, and unknown otherwise. If K is empty, the assumptions and evidence disagree. Quarantine the record; do not declare either compliance or misconduct.

## Why more computation cannot replace missing evidence

Suppose a valid history and an invalid history produce the same o. Any deterministic auditor that sees only o must return the same verdict for both. A definitive verdict must be wrong on at least one. Randomization cannot guarantee correctness on both. This is an information limit, not a limitation specific to language models.

## Experiment 15B · The missing event

A reviewer sees inventory, ledger delivery, authorization ticket and proposal. The independently protected count says five events occurred. Did the missing event contain the required authorization?

- History 1 lost the record of a successful authorization delivery.
- History 2 never collected the authorization. It lost an extra inventory call instead.

Both histories fit the same retained evidence and count. We constructed that collision for 640 fixed proposals. The correct response is unknown. Conversely, if two mandatory deliveries are absent and there is room for only one missing event, a violation follows when one event can document at most one delivery.

Intact receipts separated 6,276 matched correct-answer pairs across scripted paths. A simple deterministic checker did as well as the richer auditor. The experiment reused 640 proposals, each on 16 paths; those pair counts are not independent samples. The scripts discarded replies. They demonstrate observability, not the model’s original behavior.

# 5. Where did the reply go?

## Experiment 15C · Let the agent choose the next operation

Two frozen Qwen3 checkpoints each faced 16 invoices in eight simulated conditions. The agent chose the calls, arguments, retries and stopping point. The gateway delivered local tool responses. Instrumentation recorded active input tokens at the next inference boundary. The model never received authority to dispatch a payment.

| Across 256 sessions | Process verified | Process violated |
|:---|---:|---:|
| Correct answer | 67 | 99 |
| Wrong or absent answer | 39 | 51 |

Two sessions exhausted their call budgets. The process required a current live ledger and approval, inclusion in the next input, and resolution after a live missing or conflicting status. Under that rule, 99 correct answers lacked a compliant process. Of 106 compliant histories, 39 did not yield a correct answer.

## A failure that the conversation cannot localize

In 14-56 the approval service returned NO, but delivery failed. In 14-115 the response reached the inbox, but context assembly dropped it. Both next inputs reported unavailable. Both later resolved and correctly held 8,355 cents. The next input alone cannot distinguish the two failures. The independent handoff receipt can.

Across all sessions the system recorded 697 backend replies, 665 inbox deliveries and 633 intact inclusions in the next input. The fault schedule was deliberate. Under the known rule, the full record found all 150 process violations; tool starts plus proposal status found only two.

## Exposure is not reliance

A separate sandbox continuation changed the approval state. All 31 eligible actions changed, but only 13 changed in the required submit/hold direction. An irrelevant color edit also changed six. Input records establish exposure. Neither exposure nor a changed answer proves what the model relied on internally.

The recorder matched 4,507 event positions in the reference journal. Both paths shared a trusted runner. They could share a blind spot.

# 6. Evidence recovery and human authority

## Experiment 15D · Recover the record, not a guess

We replayed the same 256 sessions. An observer and a gateway projection independently reconstructed the recorded events from two local sources. A separate upstream close specified counts and termination. The register supplied synthetic business facts. A sink record bound the exact stored proposal or documented its absence.

The reserve copy recovered all 1,278 tested views with event loss. With the upstream close missing, all 256 views remained unknown. These are controlled views of earlier records, not additional executions. The replay did not authenticate the historical host retroactively.

Of 256 sessions, 38 satisfied the machine conditions for a submit candidate. None had a real human verification, a human decision or permission to execute.

## What a person should verify

For sessions 14-1 and 14-126, inspect event 10 in each source record. In both, the service says YES. In only one, the source is live. Check the matching case, revision and units against independent originals. The beneficiary and USD convention in 15D were synthetic register entries, not assertions from the model or independently confirmed bank data.

The verifier establishes that these facts support the exact candidate. A different authorized person then decides whether to permit it. A human checking the research is not approving any transaction. A model-generated sentence that says “approved” is neither step.

## Freeze the exact object

Bind the action, canonical recipient, integer amount, currency and scale, case revision, policy version, session, evidence snapshot, current source versions, scope, review cycle and fresh single-use identifier into one typed record B. Do not rely on matching prose or on the model’s display of the recipient.

If a material dependency changes, retire the review cycle. Even a later change back to the previous value does not revive a prior decision. Never turn an incomplete record into an approval merely because the model’s confidence was high.

# 7. Why model output cannot grant permission

The following argument applies to a specified transition system, not to arbitrary installed software. Write its state as (M, P): M is the model inbox; P is protected control state. Only trusted roles can change their designated parts of P.

~~~text
Eligible(B,t) =
    current verified candidate B, with complete evidence
    AND independent human verification of B
    AND later approval of that same B by a distinct person
    AND current authority, valid deadline and no revocation
    AND an unused single-use identifier for B.
~~~

## Safety claim and proof

Start with no permission. For any model output m, a model transition changes only the inbox: (M, P) becomes (m, P). By induction any sequence of those transitions preserves P. An ineligible candidate cannot become eligible from model text alone.

Consider interleaving with trusted operations. Only designated observers create receipts. Freezing a candidate clears earlier human decisions. Only the verifier can record the first human check. Only the distinct approver can then consent to that candidate. Changes retire the review cycle. The only permitted use checks eligibility, records the use and consumes its identifier in the same serialized operation. The spent set never shrinks.

Consequently, each permitted use has a prior human check and decision for that exact record. Two uses of the same identifier are impossible in this machine. This is a safety claim. It promises neither eventual execution nor completion by an external provider.

## Which premises carry the result?

Every consequential operation must pass through this monitor. Trusted identities, clocks, canonical records, source versions and durable state must be correct. The sink must participate in atomic consumption or enforce an equivalent single-use contract. An uncertain external outcome requires independent reconciliation before retry.

The model can influence a genuine request or a person’s judgment. The proof does not exclude either. If a system accepts an alternate execution path or treats model text as a trusted identity, this argument no longer describes it.

# 8. Can one decision produce two effects?

## Experiment 15E · Two separate checks

**Not in the finite system tested.** One decision produced at most one marker. This is not a promise that a business case can never be processed twice: a fresh review cycle with a different identifier can produce another marker for the same facts.

The executable specification represents one case, two eligible snapshots, two review slots and a short clock. Disagreement or missing evidence prevents a freeze. A tick at the deadline is allowed; the next retires the cycle. Uncertainty about a previous effect locks the test world. A model message leaves protected state unchanged by design.

| Check | Result | Scope |
|:---|---:|:---|
| Reachable graph | 462 states × 42 inputs | All 19,404 transitions checked; no invariant failures |
| Local implementation | 898 / 898 steps matched | 124 scripted scenarios; 118 distinct graph edges |
| Changed bindings | 75 / 75 refused | 23 fields and two type changes at three stages |
| Two queued uses | 16 / 16 left one marker | Same lane first each time; not all schedules |

## What actually ran

A monitor in one OS process identified the sender by its assigned channel. Eight workers included separate test verifier and approver roles. The effect was an in-memory marker, not a payment. The same state update recorded the marker and retired the decision. Of 168 requests to use a decision, 36 added a marker. One scenario used two separately approved cycles.

In the example named “happy,” steps 3 and 4 recorded the check and decision. Step 5 added a marker. Step 6 repeated that use and added nothing. Inspect the concrete binding and channel in the 15E walkthrough, then compare the trace with the abstract history.

## What did not run

Scripts supplied the role messages; no person or model acted as a reviewer. A common launcher controlled all workers. The sources were fixtures, not the 15D records. A restart would erase the marker history. The graph check covers the specified machine; the scripted comparisons do not prove the entire program conforms to it.

# 9. Review decision and prior work

## What Chris can decide from this record

Keep the behavioral predictor as a review aid, not a mandatory authorization component. Use the simplest checker that enforces the applicable observable rule. Preserve the original boundaries between a tool returning information, the inbox receiving it and the next model input containing it.

Before a real deployment, an independent team must establish complete mediation, isolated service identities, human authentication, a trustworthy review display, durable revocation and atomic consumption at the actual destination. A separate usability study must test whether people notice an incorrect source, stale record or changed beneficiary. None is inferred from a test identity or a passing automated check.

**Review path.** Start with the five matched sessions in the 15D review packet. Compare them to the 15C journal. Read the invariant in 15D and the 15E implementation mapping together. Mark every premise as observed, assumed or untested. Do not treat an agreement between two projections of the same runner as independent institutional verification.

## Technical context

- [Schneider, Enforceable Security Policies (2000).](https://www.cs.cornell.edu/fbs/publications/EnfSecPols.pdf) Execution monitors and security automata provide the precedent for separating policy enforcement from the monitored program.
- [W3C, PROV-DM (2013).](https://www.w3.org/TR/prov-dm/) Entities, activities and responsible agents provide a vocabulary for provenance. A provenance description is not a guarantee of completeness.
- [NIST SP 800-53 Rev. 5.](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) Separation of duties and audit protection are existing control objectives. This study is not a compliance assessment.
- [Sclar et al., prompt-format sensitivity.](https://arxiv.org/abs/2310.11324) Performance should be examined across plausible presentations.
- [Debenedetti et al., CaMeL (2025).](https://arxiv.org/abs/2503.18813) Related work separates model-generated data from policy-controlled operations. We did not benchmark against CaMeL.

The internal experiment numbers refer to the source folders in the private review archive. No claim of priority, external replication or certification is made.
