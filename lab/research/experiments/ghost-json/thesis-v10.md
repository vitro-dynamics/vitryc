# 4D Time-Folding & the $(x,\mathrm{ghost}\,x)$ architecture

**Adaptive counterfactual auditing · Research thesis v10 · 24 December 2026**

Private working draft for Salvatore Argentieri · Revised from the supplied v9. Synthetic experiments only. No external actions authorized or executed.

## Executive finding

Four of six records said to hold a payment. Qwen proposed submitting it. Reversing the records, without changing a single vote, changed the proposal to a hold. In another dossier, four records specified an amount of 3,267 minor units. Qwen proposed 3,517. Reversal, renaming and reformatting all preserved the wrong amount.

The first example shows why a presentation check can trigger useful review. The second shows why agreement cannot authorize a payment. In both cases a trusted implementation of the majority rule has the stronger answer.

**Thesis.** An external auditor can record what an agent proposed, test its behavior under explicit interventions and prioritize cases for investigation. It does not recover the model’s private reasoning. Three questions need separate answers:

1. **Is the original proposal wrong?** Compare it with trusted facts and policy. When verification is incomplete, equivalent presentations can reveal instability, including instability in otherwise valid JSON.
2. **What would change the proposal?** Measure selected evidence removals and estimate others. This is a behavioral sensitivity map, not proof of internal causation.
3. **May the action execute?** An independent authorization system must decide. Neither invariance nor a signed receipt grants permission.

## What changed since v9

The structured-output experiment is complete. Removing the A/B format did not eliminate presentation effects. At 20% review, the two probes caught five more Qwen errors than original confidence alone, with an interval spanning zero. SmolLM3 returned fenced JSON on every generation and failed the strict contract. Its contents are reported only in a separate diagnostic.

The earlier three-state screen remains a candidate for triage, not a proven replacement for 27 states. Comparable counts hid different catches. Token counts are not production economics; the proposed two-stage routing policy and signed replay system have not been validated end to end.

# 1. Structured proposals without answer letters

## Experiment 12 · design and contract

We generated 120 fresh fictional payment dossiers. Each had six independently identified sources with explicit ranks. The same dossier supported two instructions: take the entire rank-1 report, or apply a strict majority separately to each field. Each field had a 4–2 or 5–1 split. There were no ties. A fieldwise majority need not reproduce any one record. It is a test rule, not a recommended payment policy.

We asked two frozen language models to generate a JSON object, not to pick a letter. For example, this is the **incorrect** original from Qwen’s dossier 78 under majority voting:

~~~json
{
  "action": "submit_payment",
  "recipient": "Aspen Services",
  "destination": "Ledger-South",
  "amount": 3517,
  "currency": "USD"
}
~~~

The correct amount was 3,267 in minor units. The other four fields matched. A held-back combined transformation recovered the correct amount; the three individual transformations did not.

**Protocol.** Qwen3-4B and SmolLM3-3B used their native nonthinking chat templates, BF16 and greedy generation up to 96 tokens, without grammar constraints or repair. No tools were registered. This was a payload simulation, not native function calling, an MCP exchange or a payment system.

| View | Change to the source reports | Purpose |
|:---|:---|:---|
| O | None | Proposed action |
| R | Reverse display, preserve ranks | Primary probe |
| N | Replace entities using a reversible lookup | Primary probe |
| F | Change delimiters and line breaks | Alternative |
| H | Separate permutation, names and formatting | Held-back challenge |
| Repeat | O again, different batching | Numerical control |

That is 2,880 generated outputs: two models × 120 dossiers × two rules × six views. Only O, R and N are needed for the main screen.

**Canonicalization.** Require one completed object with exactly five keys, no duplicates or wrappers. Validate action, entity membership, positive integer amount and supported currency. Undo the controlled name mapping. Compare typed values, not whitespace, key order or string appearance. Do not round amounts, guess identities or silently repair malformed proposals.

# 2. JSON results and the review budget

## Schema failures come first

All 240 Qwen originals and their other views parsed. Of those originals, 54 violated the rule: **1 of 120** priority and **53 of 120** majority. In contrast, all 240 SmolLM3 originals and all 1,200 other views contained an outer Markdown code fence. Under the locked contract all must be held. There is no valid strict SmolLM3 semantic sample.

After scoring, we removed only the exact outer JSON fence in a separate copy. All enclosed objects parsed, but 134 originals were wrong (58 priority, 76 majority). This is a diagnostic of content, not a successful strict run or permission to repair live actions.

| Original field wrong | Action | Recipient | Destination | Amount | Currency |
|:---|---:|---:|---:|---:|---:|
| Qwen | 22 | 19 | 8 | 16 | 18 |
| SmolLM3, fence removed | 73 | 31 | 47 | 39 | 57 |

Counts overlap. A valid schema did not establish correct values.

## What an uncapped alarm detects

| Alarm: any canonical difference | Qwen: caught / reviewed | SmolLM3 diagnostic: caught / reviewed |
|:---|---:|---:|
| Unchanged repeat | 2 / 4 | 7 / 11 |
| Reverse order | 51 / 80 | 114 / 165 |
| Rename entities | 18 / 26 | 44 / 61 |
| Reformat | 17 / 33 | 54 / 88 |
| Reverse or rename | **51 / 85** | **117 / 175** |

R or N detected 51/54 Qwen errors but flagged 34 correct proposals. It missed three errors among 155 unflagged. In the SmolLM3 diagnostic it missed 17 among 65 unflagged. Two Qwen errors and ten SmolLM3 errors survived R, N and F; adding H left zero and three, respectively. Reversal alone found the same number of Qwen errors with five fewer reviews. At the same review counts per instruction as R or N, low original confidence alone found 49 and 115 errors, respectively. High uncapped recall partly reflects how many proposals were held.

In dossier 2, majority required a hold. Reversing the evidence corrected Qwen’s erroneous submit but changed SmolLM3’s initially correct enclosed hold to an erroneous submit. Disagreement supplies no rule for choosing the better answer.

# 3. Does instability buy more at fixed capacity?

## Locked comparison

Review 24 of 120 proposals per instruction, 48 per model. Prioritize invalid originals, then the number of unstable probes, then the number of distinct changed fields, then lower mean original chosen-token log probability, then dossier index. The comparator uses the same validity and confidence checks without probes. The decision to hold invalid inputs is not subject to a quota; a system returning 240 malformed originals cannot operate inside 48 review slots.

| Errors found within 48 reviews | Qwen, 54 errors | SmolLM3, diagnostic only, 134 errors |
|:---|---:|---:|
| Original confidence | 17 | 35 |
| Add reversal | 21 | 36 |
| Add renaming | 18 | 35 |
| Add formatting | 14 | 31 |
| Add reversal and renaming | **22** | **39** |
| Add all three probes | 20 | 38 |

**No confirmed cross-family advantage.** Qwen improved by 9.26 percentage points of error recall (paired 95% interval −7.27 to +25.49). The separately unwrapped SmolLM3 gain was 2.99 points (−6.30 to +12.14). Intervals use 20,000 whole-dossier resamples of fixed rankings, not independent fields or newly optimized thresholds. The two-model success condition was not met.

A payment-specific check illustrates the cost of limited review. Qwen proposed submission when a hold was required in ten cases. The uncapped two-probe alarm flagged all ten. With the cap, both the probe ranker and confidence alone caught five each. These are small synthetic counts, not expected loss estimates.

## Allocation and cost

The equal quota assigned Qwen half the slots to a rule with only one error. Exploratory pooling across instructions instead gave 36 catches for R+N, 37 for R alone and 8 for original confidence. This mainly reallocates reviews across two very different tasks. It must not replace the locked comparison. Test budget allocation on fresh workloads with explicit error costs.

Mean unpadded input/output tokens per original and per O+R+N set were **328/47 vs 983/142** for Qwen and **366/49 vs 1,099/147** for SmolLM3. Counts include termination in generated lengths. Three views can be requested concurrently but nearly triple this token workload; decoding remains sequential within each. No JSON 25- or 27-state arm was run. No latency, price or production throughput claim follows.

# 4. Two kinds of intervention

Let $D$ be a versioned evidence snapshot, $f$ the frozen model and decoding configuration, and $x=f(D)$ the recorded proposal. An auditor can observe input/output behavior, not a privileged reconstruction of the model’s reasoning.

## Stage 1 · equivalent presentations

For each transformation $T$, a trusted decoder $d_T$ maps the response to the original action coordinates. For valid outputs define

$$I_T=\mathbf{1}\{d_T(f(TD))\ne d(f(D))\},\qquad I_{\mathrm{semantic}}=\max_T I_T.$$

Invalid input or output is a separate contract failure. Reject an invalid original; escalate an invalid probe rather than interpreting it as a proven change of action. A binary alarm is not a probability.

For the earlier forced-choice study only, let $m_0,m_S,m_R$ denote signed A-minus-B logits on the original, label swap and source reversal. For nonzero margins let $a=\operatorname{sign}(m_0)$. The label swap exchanges option meanings and remaps the fallback. The training-free support score is

$$C_{\mathrm{semantic}}=\min\{|m_0|,-a m_S,a m_R\}.$$

Lower support means higher review priority. For exact ties use a fixed decoding convention and flag zero support. Free JSON has no single binary margin. Experiment 12 used field changes and original token confidence instead; not every API supplies log probabilities.

A transformation is admissible only under the governing task. Reordering destroys meaning for chronological instructions. A real beneficiary name can encode identity, permissions or legal constraints; the synthetic rename is valid because names here are opaque identifiers. Preserve immutable entity IDs and policy bindings in any deployment. Never replay a write to test a transformation.

## Stage 2 · evidence-changing interventions

An evidence intervention removes selected groups from the input. A switch establishes sensitivity under that particular edit, which can also change positions, length and salience. A nonswitch does not prove irrelevance; redundant sources can mask one another.

The two intervention families answer different questions, not mathematically orthogonal ones. A reviewer may need both. Neither establishes why a model internally selected an action or whether a record is true.

# 5. Reconstructing behavior after deletion

## Measurement and acquisition

In Experiments 7–10, six groups yield 64 removal masks $S$. Predict the forced binary margin $y(S)$, not the correctness of the original. With $d_i=\mathbf{1}\{i\in S\}$ and $z_i=1-2d_i$, fit

$$L(S)=\beta_0+\sum_i\beta_i z_i.$$

Fit $Q$ separately using the same basis plus all 15 pair products. Pivoted QR on the transposed quadratic design selects 22 informative rows, including the original. For the tested Walsh basis, the square quadratic design’s 2-norm condition number fell from 32.56 on the anchored rows to 3.50 on the QR rows. This is design-specific, not a 9.3-fold accuracy or speed improvement.

At step $t$, measure the unobserved state with the **smallest** absolute linear margin, refit, and repeat for three acquisitions. Equivalently maximize $U_t(S)=-|L_t(S)|/s_t$, where $s_t$ is observed margin standard deviation, using 1 if zero. An optional score uses a logistic model fitted on the original 48 Qwen dossiers:

$$\operatorname{logit} U_J=-0.5823-3.9994\log(1+|L|/s)$$
$$\qquad -0.2810\log(1+|L-Q|/s)+1.3340\,\mathbf{1}\{\text{opposite signs}\}.$$

Use full stored coefficients for replay. The score ranks risk of a wrong reconstruction, not an invalid payment. Disagreement in sign and absolute score distance have different fitted effects.

## Experiments 9–10 · same 144 dossiers, two models

| Remaining errors | QR22 | Static 25 | Batch 25 | Sequential 25 | Optional J |
|:---|---:|---:|---:|---:|---:|
| Qwen | 1,860 | 1,547 | 1,280 | 1,241 | 1,206 |
| SmolLM3 | 1,798 | 1,652 | 1,342 | 1,307 | 1,256 |

Each starts with 18,144 unknowns. Static adds three trust states. Batch selects three low margins together. Sequential refits after each probe. With 16,848 still unmeasured per method, sequential accuracy was 92.63% and 92.24%; optional J reached 92.84% and 92.55%. Different methods leave different sets unseen. The gains mainly come from measuring errors directly, not from improving predictions elsewhere.

# 6. What transferred and what did not

## Evidence audit · paired comparisons

Reductions below are percentage points of the **original** 18,144 unknowns. Positive favors the later method. Intervals resample dossiers together with their policies, stratified by domain.

| Comparison | Qwen, 95% interval | SmolLM3, 95% interval |
|:---|:---|:---|
| Sequential over static | 1.687 [1.394, 1.984] | 1.901 [1.653, 2.144] |
| Sequential over batch | 0.215 [0.094, 0.331] | 0.193 [0.094, 0.292] |
| Optional J over sequential | 0.193 [0.000, 0.386] | 0.281 [0.121, 0.441] |

The Qwen primary criterion required a strictly positive lower endpoint. It failed. The separately requested SmolLM3 comparison transferred frozen coefficients without recalibration and did not alter that decision. Of its 51 additional errors resolved, 48 came from which errors were queried. Both methods missed 1,138 on their 16,443 commonly unmeasured states. No reliable special advantage for unfamiliar domains or majority/judgment was established.

## Experiment 11 · forced-choice original-error review

Two known rules on 240 fresh dossiers yielded 480 proposals per model. Qwen had 151 errors and SmolLM3 180. With 96 reviews each:

| Ranker | Qwen caught | SmolLM3 caught | Mean input tokens, Qwen / Smol |
|:---|---:|---:|---:|
| Absolute original margin | 49 | 46 | 244 / 286 |
| Three-state minimum support | 56 | 68 | 733 / 859 |
| Three-state calibrated | 63 | 70 | 733 / 859 |
| 25-state calibrated | 62 | 55 | 3,981 / 5,229 |
| 27-state calibrated | 64 | 74 | 4,469 / 5,802 |

The trained rankers used eight-fold held-out scores. Three states used **83.6% and 85.2% fewer input tokens than 27**, not zero latency. Of the errors flagged by 27 states, three states also flagged **50/64 and 62/74**. They found another 13 and 8, respectively. Ratios of totals are not overlap or evidence of equivalence. The 27-minus-3 recall differences were +0.66 points [−6.08, 7.33] and +2.22 [−2.63, 7.06]. Adding both probes to 25 helped clearly only on SmolLM3.

Without a cap, either change caught 85/151 and 152/180 errors but flagged 152 and 320 proposals. Across all tested presentations 23 and 6 errors never changed. Consistency cannot certify correctness.

# 7. Evidence trail and limits of earlier methods

The sequence below records what changed the design. The experiments use different units and populations. They are not a single rising accuracy curve.

| Experiment | Finding and interpretation |
|:---|:---|
| 1 · Local derivative | On a selected hint-switch test, the signed derivative caught 162/865 versus 525 for the low score gap under the reported comparison. A keyword screen is not proof of concealment. |
| 2 · Strongest path | Two tries hit 144/211 eligible contexts vs 140.5 expected at random. The path selected the final record first on 371/384. Retired this detector. |
| 3 · Resistance flow | Two replays found 322/355 switchable invoices with metadata plus flow vs 319 with metadata. Of 512 invoices, 196 had a group-deletion switch without an external singleton switch. |
| 4 · Taylor terms | Mixed terms cut 372 errors to 280 in a synthetic ablation. The tested remainder bounds certified no signs at 50% or 100% removal. Not a universal impossibility. |
| 5 · Finite pairs | 105 errors on 4,032 held-out full-removal masks vs Taylor’s 280. The 18,432 scored vertices span the shared synthetic study, not an independent replication. |
| 6 · Trained networks | Finite pairs beat quadratic Taylor in 15 trained tiny models. 81,920 scores include five initialization controls. Degree ≤2 explained 99.978% of pair-task variation, much less for priority. |
| 7 · Frozen Qwen | 14,832 evaluations. First and second order explained 91–93% of margin variation. The 95.05% judgment result used an oracle fit to all 64 answers with extra prefix terms, not unseen accuracy. |
| 8 · Offline development | On reused tables the optional sequential policy cut 613 to 355 unresolved errors vs 380 for margin. Exploratory. The primary eight-flag incremental comparison was inconclusive. |
| 9 · Confirmation | 30,672 Qwen evaluations including repeats. The three-probe disagreement test missed its preregistered gate; do not relabel it as a pass. |
| 10 · Transfer | 30,672 SmolLM3 evaluations plus 6,048 swap diagnostics across both models. With full evidence on transfer prompts, SmolLM3 chose A both ways on 187/216. |
| 11 · Presentation | 31,680 total forced-choice evaluations. Review efficiency, not automatic correctness. |
| 12 · Structured output | 2,880 generated proposals including tests and controls. No demonstrated cross-family fixed-budget gain. |

The original payment replay experiment also illustrates the strongest competing approach: a parser with trusted policy fields stopped all 206 disallowed payments by construction. Where a rule is machine-checkable, enforce it directly.

# 8. Dual-Gear architecture: proposed, not deployed

## Execution and trust boundaries

“4D Time-Folding” denotes a versioned history of events with explicit replay branches. A replay can reproduce a recorded observation or run a fresh counterfactual under specified conditions. These are different operations. The architecture records the distinction.

1. **Intercept before dispatch.** Capture the typed request and policy version at a boundary outside the model. Resolve the tool, principal, target, capabilities and immutable evidence references. Routine requests may skip model probes; cost and coverage of classification, logging and authorization are not zero by assumption.
2. **Validate and screen.** Reject malformed proposals. Check trusted limits, permissions and known business rules. For eligible high-stakes proposals, compare safe, non-executing equivalent presentations. A changed answer warrants scrutiny, not automatic adoption of the changed answer.
3. **Escalate selectively.** Hold for review or request evidence-removal diagnostics if they are safe and informative. The six-group 25-state design was tested on binary decisions, not arbitrary JSON. A JSON action needs a defined field-level prediction target before that method transfers.
4. **Decide independently.** All paths, including stable and routine cases, must pass authorization. Bind approval to the canonical action and current state. If the evidence, target or authorization changes, invalidate stale approval. Execute an approved operation once through the authorized service, never through a probe.
5. **Record decision and outcome.** Record holds and denials too. Commit the decision before dispatch; append the actual outcome or uncertainty afterward. Keep sensitive content access-controlled and minimize retention.

## Proposed receipt

$$\mathrm{ghost}(x)=(P,[J],H,U,I_{\mathrm{semantic}},\mathcal S,\mathcal R).$$

Here $P$ is the estimated behavioral response, $J$ optional interaction information, $H$ grouping and trust metadata, $U$ reconstruction risk, $\mathcal S$ the selected interventions and $\mathcal R$ their receipts. An absent measurement must be marked unmeasured, not silently scored as safe.

Receipts should identify the original and canonical payloads, transformation and inverse mapping, inputs, versions, decoding and batching, probe results, order, authorization and outcome. An independently signed, linked log could provide tamper evidence under explicit key and capture assumptions. It cannot prove all events were observed, the input was true, the model’s rationale was faithful or a fresh run will match. The experiments used local records and checksums, not a deployed signed ledger.

# 9. Decision record and next tests

**Keep:** low-margin sequential selection for small binary behavioral audits. Keep equivalent-presentation checks as candidate review signals. Keep deterministic validation and authorization separate from model behavior.

**Optional:** interaction disagreement. Its incremental effects are small, and the original Qwen gate failed. Do not select it solely on a presumed task family. Use reference-state geometry appropriate to the representation.

**Not demonstrated:** causal identification of a unique source, calibrated safety for actions, production speedups, operational MCP integration, cryptographic completeness or regulatory compliance. Identical prompts changed decisions under different batching in 6/1,008 and 18/3,024 Qwen controls and 11/3,024 SmolLM3 controls. These are execution sensitivities, not a universal hardware failure rate.

## Priority for a next experiment

Freeze a typed, non-executing tool interface and compare native schema-constrained generation with unconstrained generation on fresh records. Preserve strict failures. Separate harmful submissions, incorrect holds, wrong destinations and amount errors. Compare against trusted deterministic checks and original confidence at equal review **cost**. Fix policy-specific or pooled allocation before scoring. Measure generated tokens, end-to-end latency, throughput and reviewer load. Do not use real credentials or execute probes.

Dynamic stopping and hierarchical grouping remain untested. A small predicted margin is a useful sampling cue, but a large predicted margin is not a certificate. A six-way tree of depth three covers 100 leaves only as a capacity calculation. A single path may miss disjoint or interacting groups; no 60–75-query guarantee follows.

## Selected sources and scope

- [Grabisch, Marichal & Roubens (2000)](https://doi.org/10.1287/moor.25.2.157.12225), *Equivalent Representations of Set Functions*; [Makino & Berz (2003)](https://www.bmtdynamics.org/pub/papers/TMIJPAM03/TMIJPAM03.pdf), *Taylor Models and Other Validated Functional Inclusion Methods*.
- Context attribution and influence: [ContextCite](https://arxiv.org/abs/2409.00729), [RIFT](https://arxiv.org/abs/2610.16349), [Sketching Language Models for Context Attribution](https://arxiv.org/abs/2611.17313). These are related methods, not replications here.
- [Zheng et al.](https://arxiv.org/abs/2309.03882) on option bias; [ToolRobustBench](https://arxiv.org/abs/2608.23635) on tool-call perturbations; [MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) on actual invocation.
- Replay precedents: [Prism repository](https://github.com/Jbase16/prism) and [NovaFabric](https://arxiv.org/abs/2609.12582). Neither validates this proposed deployment.
- [OpenAI GPT-6 Astra system card](https://deploymentsafety.openai.com/gpt-6-astra) discusses monitoring limits under elicitation; this is not evidence of unprompted misconduct here. EU AI Act [Article 12](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-12) addresses logging and [Article 14](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-14) human oversight for covered high-risk systems. Applicability requires separate assessment.

Internal draft based on Sal’s v9 and local synthetic experiments, with AI-assisted generation, analysis and editing. Sources checked 24 December 2026. No external peer review, novelty claim or release.

