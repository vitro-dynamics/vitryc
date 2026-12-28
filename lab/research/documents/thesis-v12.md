# Argus v12 | What can the record prove?

Private research draft for Salvatore Argentieri and Chris · 24 December 2026 · Experiments 01–16G. Human review pending. No model or person authorized a real action in these studies. The mathematical results concern stated rules, not universal AI reliability.

## 1. The $47.23 question

Two Qwen3-14B sessions proposed the same $47.23 payment. Both called the ledger and approval services. Both saw YES. In one session the approval was current. In the other the service fell back to a cached answer. Only one complied with the rule.

The output, the fact that a tool was invoked and the presence of a YES cannot settle that distinction. The source of the result and whether the correct result reached the next model input can. Even that is evidence of exposure, not proof of why the model chose its answer.

The central claim: **An independent auditor can establish a fact about an execution only if the evidence preserves the distinctions that matter to that fact.** When the record does not settle it, the auditor should show what remains possible, which evidence would settle it and which actions must wait.

## 2. From error prediction to evidence

Experiments 01–12 tested whether changes to model inputs and internal or behavioral measures could flag unreliable answers. Some simple methods beat more elaborate ones. Experiments 13–14 separated output format from business correctness, changed presentation on matched inputs and scaled to a larger model. A well-formed proposal is not proof of a valid check.

In 15A the detailed 14B review queue contained 167 of 174 errors in 256 flags, but 89 flags were correct proposals. A simpler pooled method found the same number of errors. On 4B the detailed method gained 3.06 percentage points over pooling, below the five-point target. Use risk estimates to prioritize review, not establish facts.

15B held answers fixed. Ordinary deterministic checking also solved the clean receipt pairs. In 15C, the agents selected their tools. Separate collection matched 4,507 event positions, subject to a shared runner. Across 256 sessions:

| Archived answer label | Required checks observed | Process failed |
|---|---:|---:|
| Correct | 67 | 99 |
| Not correct, including no proposal | 39 | 51 |

Thus **99 of 166 correct proposals lacked the required process**, while 39 passing the process check did not produce the right answer. This is a deliberately stressed synthetic sample, not a loss rate. Invocation alone flagged 2 of 150 process failures; checking the full evidence path flagged 150. This comparison is against a weak baseline, not against a mature governance platform.

## 3. Four claims, four verdicts

Keep the following assertions separate, each bound to an identity, a version and an effective time:

- **Answer:** the proposal matches authoritative business facts and the decision rule.
- **Process:** required sources and steps reached the prescribed observation points in time.
- **Authority:** the required people independently approved this exact proposal and it is still eligible.
- **Effect:** the authoritative destination committed the intended operation.

Let H be a feasible history, M(H) its trusted observation and p(H) the Boolean claim. Form the set of compatible answers:

    J(o) = { p(H) : M(H) = o }.

After mandatory admissibility checks, {1} means verified; {0} violated; {0,1} unknown; the empty set inconsistent. In the last case quarantine the evidence. Failure to observe a required close is treated as unknown in our recovery protocol. A blocked operation does not by itself establish misconduct.

**Criterion.** A correct, decisive auditor on every feasible observation exists if and only if M(H₁) = M(H₂) implies p(H₁) = p(H₂). Otherwise the same input requires two outputs. Conversely, return the common value in every feasible observation class. This is an information condition, not a computational efficiency guarantee.

For a fixed policy and time, adding compatible facts narrows the set. A singleton verdict cannot switch to its opposite merely by adding consistent constraints. A later withdrawal changes the time being evaluated. It need not contradict the earlier historical fact that approval existed.

## 4. A compact shadow for a specific policy

Project each trusted event to the distinctions relevant to a policy. Update the state by S(t+1) = δ(S(t), φ(event)). The projector bears the cost of validating identity, source, freshness and the delivery path. A compact shadow is not a substitute for original evidence if the projector is disputed or the policy changes.

16B: conditional on a closed session and bound proposal, accept a qualifying ledger L and either an ordinary approval-service result A or an exception P followed later by resolution R. Other events get no credit. A includes YES and NO. Observing a denial completes the check, not permission to pay.

Two ledger states times three approval states (absent, pending, complete) suffice. To prove minimality consider the prefixes empty, P, A, L, LP and LA. If ledger status differs, append A. Otherwise append L to separate complete from incomplete, or LR to separate pending from absent. Every pair is distinguishable. **Six states are necessary for this abstract language**, not for the entire system. The archive traversed four, since ledger always came first.

A fixed local approval code must distinguish no credit, ordinary result and exception. The archive contains a conflicting pair for every possible merger, so none of the eight binary codes suffices. This does not prevent storing a final yes/no verdict in one bit. With one result hidden, operation plus a qualification bit settled 645/697 views; the remaining 52 required more information under the allowed completions. Keeping the exact validated category settled all by construction.

16D: for k independently addressed copies, conjunction needs 6^k distinguishable configurations. Drive any component independently, then distinguish two tuples by separating one differing component and sending LA to all others. Four copies yielded 1,296 states. Under identical broadcast to identical copies only six were reachable. Store the current tuple, not an enormous transition table. If observations share gaps, two individually unknown conditions may nevertheless be jointly impossible. Local uncertainty sets alone cannot always resolve a combined policy.

## 5. Time changes the answer

16E tests a different policy. The latest grant, denial, conflict or withdrawal supersedes earlier authority. A grant lasts through one tick. The ledger check persists. A fresh grant can follow withdrawal. The example is a policy choice, not a legal rule.

Across all 55,987 strings up to length six, requiring a ledger and any earlier grant produced 13,642 false positives. Checking only for a fresh grant still produced 12,456. Taking the latest result but ignoring age produced 340. Tracking ledger, latest authority and capped age agreed with the reference throughout. Each update preserves those three statistics by construction.

A ledger, a grant, then a withdrawal is the shortest practical explanation: **the earlier grant is true history and insufficient present authority**. Process history and current permission need separate state.

## 6. Missing evidence and independent replay

15D recovered 1,278 damaged views when a complete reserve existed. All 256 missing upstream closes remained unknown. An internally consistent record does not by itself establish that all material events were captured.

16F: consider every subset of missing call results on 256 archived sessions, with operation order, binding and closure retained. Stop when all admissible completions agree. The optimal worst-case read count is zero when settled; otherwise take one plus the minimum over candidate reads of the maximum remaining cost over their possible answers. Compare with reading in order under the same stopping rule.

Across 1,912 overlapping views, fetching everything cost 3,020 symbol reads. Chronological stopping and the minimax strategy both cost 1,934, tying on every view. A retrospective certificate cost 1,626 but uses hindsight. Of the 1,086 reads saved, 860 were avoided because the observation already settled the question. Another 106 missing categories followed from their operation name alone. After review, preferring the latest instead of earliest equally optimal read took 1,732 reads under the same worst-case guarantee. It helped on 255 views and hurt on 53. Only six operation sequences occur here. This is an exploratory ordering clue, not a validated gain. No latency or labor savings were measured.

16G: incremental evaluation, batch reconstruction and checkpoint resumption agreed at 953 archived and 380,713 synthetic temporal prefixes including empty prefixes. These collapse to 21 and 55,987 distinct symbol prefixes, not independent trials. For a deterministic policy the proof is induction from identical initial state, event order, projections and policy. Record identity is a separate condition: duplicating a call left every one of 697 archived final verdicts unchanged. Order and content checks against a trusted local reference rejected every tested changed record. These fixtures did not establish external authenticity.

Reserve three terms: **reconstruction** reads retained evidence; **policy replay** recomputes a verdict; **counterfactual replay** changes an assumption on a separate branch. None recovers hidden cognition. Historical review must not trigger the original operation.

## 7. Trust, authority and effects

For n redundant witnesses to one fact, suppose a single failure can affect up to w reports. Other witnesses report truthfully. A positive threshold q blocks a false confirmation if q > w, and tolerates silence if q ≤ n − w. Both are possible exactly when n > 2w. In 16C only 17 of 52 five-role partitions supported both properties with two of three raw witnesses. All 17 had three separate evidence domains. Distinct role names do not prove independence. Do not vote complementary facts or substitute witnesses for required humans.

15E checked 19,404 edges of a 462-state abstract system. Its separate process traces matched 898 steps covering 118 distinct edges. This is not general implementation equivalence. The marker was volatile, the roles synthetic and the launcher shared.

16A isolated the next boundary: 120 interrupted attempts gave no acknowledgement. On reopening the local store, 96 had not committed and 24 had. One-use decisions alone allowed two markers for the same obligation in 40/72 constructed worlds. With an additional stable unique obligation key, 0/72 did. A transaction adds the spent decision and marker together or neither. Uniqueness on both coordinates preserves at-most-once for each stored key by induction. This presupposes a reliable mapping of real obligations to keys. It neither guarantees eventual delivery nor covers an external payment system.

## 8. Where there might be a product

The practical hypothesis is an independent case report for an accounts-payable reviewer, not another general agent dashboard. At a disputed payment, present the answer, process, authority and effect separately. Cite the decisive evidence or show two compatible histories with opposite outcomes. Identify whether the next useful fact is a live-source receipt, a withdrawal record or a destination acknowledgement. Abstain when the boundary is unavailable. For hosted models, report what the client submitted, not unobserved internal model input.

A fair alternative is the customer's normal workflow history, existing gateway policies, accounting records and a straightforward reconciliation query. Compare these with exactly the same access to evidence. Measure false clearance first, correct dispositions, unresolved cases, requested records and reviewer time. Attribute gains separately to better capture and better reasoning. Stop if ordinary tooling solves the problem equally well or the necessary records cannot be independently obtained.

No customer demand, independent identity, production durability, patentability or scientific priority is established. Before a PoC, define one business obligation across revisions, who controls each evidence source, and what constitutes final settlement. Retain a second policy and unseen cases for an independent test. Human review is the next decision, not an authorization to deploy.

See the evidence index and related-work note in the package for scripts, scope and primary sources.