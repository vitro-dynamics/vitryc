# Argus | What can the record prove?

Private working theory · after Experiment 16 · not a release or a replacement for the frozen v11 record.

**A proposal is not proof of its history. A history is not permission. Permission is not proof that an action occurred.** Each question requires its own observation.

## 1. One payment, four separate questions

Two agents propose the same $47.23 payment. One received a current approval; the other received a cached answer. Their proposals agree. Their processes do not. Now suppose a reviewer grants permission but the writer stops before sending a receipt. Did the payment happen? The answer cannot be read from the approval. In our experiments only a harmless marker existed.

Keep four claims separate:

1. **Answer:** Does the proposal match authoritative facts and the decision rule?
2. **Process:** Did the required evidence pass through the required steps before the proposal?
3. **Authority:** Did the prescribed people authorize this exact version while the checks remained valid?
4. **Effect:** What did the authoritative destination actually commit for this obligation?

For each claim keep a verdict and its supporting evidence. Risk estimates may rank reviews; they are not facts or permission. A correct answer can fail process. A valid process can precede a calculation error. Evidence in the input is not proof the model used it.

## 2. The limit of an auditor

Let H range over histories allowed by explicit assumptions. Let M(H) be the observation and p(H) the yes/no fact under review. For observation o form

    C(o) = { H : M(H) = o }
    J(o) = { p(H) : H in C(o) }

The verdict is verified for {1}, violated for {0}, unknown for {0,1} and inconsistent for the empty set. First apply any admissibility checks the policy requires, such as a trusted session close. Do not declare success by vacuous truth on contradictory inputs.

**Criterion.** An always-correct, always-decisive auditor of p exists exactly when equal observations imply equal p. Necessity: a function of the same observation must return the same result. Sufficiency: return the common value on each nonempty class. This is an information condition, not a claim of an efficient implementation. If opposite histories remain possible, no increase in model size can guarantee a correct decision from that observation alone.

More compatible trusted evidence narrows C by intersection. A singleton verdict can stay the same or become inconsistent, never flip to its opposite merely by adding constraints. Changing the policy, trust assumptions or effective time is a different question. Under an incomplete but conservative model that includes the true history, singleton verdicts remain sound; an unknown may be avoidable with better modeling.

## 3. The smallest monitor for one policy

Once observations have been validated and categorized, the 15C process rule needs only two pieces of memory:

- Ledger: absent or seen.
- Approval check: not established, exception observed awaiting resolution, or complete.

A qualifying ledger sets the first flag. An ordinary approval result completes the second, including a denial. A qualifying exception moves the initial approval state to pending. A qualifying resolution completes a pending check. All other transitions preserve the corresponding state. Accept only ledger seen plus check complete, subject separately to closure and proposal binding.

**Exactly six states** for deterministic recognition of this language of complete symbol strings, not six states for the whole system. Two times three gives a construction. For a lower bound consider the prefixes empty, P, A, L, LP and LA. They reach all six states. If their ledger flags differ, append A: only the ledger-present prefix passes. If ledger flags match but approval progress differs, append L to distinguish complete from incomplete, or LR to distinguish pending from absent. Thus each pair requires distinct memory. This standard distinguishable-prefix argument is independent of sample size.

**Exactly three local approval categories** when the operation is known and the code must preserve all future policy distinctions. A vs P and A vs no credit differ after a ledger with no later resolution. P vs no credit differ when resolution follows. Two bits of fixed-width storage suffice for the three categories, one cannot. The archive contains actual pairs for every distinction. This is not a lower bound on storage of a final answer or a universal record-retention prescription. If the policy changes, retain original evidence for revalidation.

With gaps, track the set of possible states, not a guessed state. Each step takes the union of successors under the allowed symbols. By induction this equals the set reachable by all allowed completions when slots vary independently. If correlations matter, the independent product is a conservative overapproximation provided it contains every real completion. This explains the difference between an archive collision and a theoretically possible collision.

## 4. When are witnesses independent enough?

For n redundant channels witnessing one fact let w be the largest number subject to a single common failure. Confirm with at least q positive reports. To rule out a false confirmation from one faulty domain, q must exceed w. To keep confirming true facts after one silent domain, at most n − w votes can be required. These bounds are also sufficient under the stated one-domain model:

    w < q ≤ n − w. A threshold exists exactly when n > 2w.

For three channels controlled 2+1, avoiding a false confirmation needs three votes; surviving silence needs at most one. No channel threshold can do both. Counting distinct domains instead avoids double counting but cannot restore availability with only two domains. This is a static observation rule, not a distributed consensus theorem. A shared source error outside the assumed domain map defeats the premise. Human duties are conjunctive requirements, not additional votes to compensate for missing facts.

## 5. What may become an effect?

Bind an immutable proposal B to its evidence, policy and revision. Let d denote the particular decision and k the stable business obligation. A permissible **new** marker requires at commit time: valid machine checks, positive verification and subsequent authorization on the same B by distinct eligible principals, continuing freshness, no withdrawal, and no earlier use of d or k. Model output cannot create these protected records by assumption. A record of a past commit is a historical fact, not a fresh grant.

Let S be the set of spent decisions and M the stored pairs (d,k). Start empty. An atomic transaction either adds d to S and (d,k) to M together or changes neither. Enforce uniqueness of both coordinates and immutable mapping from d to k. Inductively S equals the decision projection of M, and each k occurs at most once. Without the second constraint, (A,X) and (B,X) are a counterexample. If one obligation is assigned two keys, the database cannot identify the mistake. If two legitimate installments share a key, the control can block valid work.

**After silence, reconcile.** Before-commit and after-commit exits can both produce no reply. Classify from the authoritative destination under a finality rule. Until then label the outcome unknown, not failed. A local record of intent does not prove an external effect. At most once does not guarantee eventual execution. The 16A test covers only a single local transaction; incorporating separate human identities and external destinations remains untested.

## 6. Research decision before a prototype

The strongest justified claim is conditional: for a specified policy and trusted observation boundary, we can identify exactly which distinctions a record must preserve, abstain when it cannot settle a fact, and state what additional assumptions make a one-use effect enforceable.

The next review should settle three concrete counterexamples, not add another model:

- **Policy:** A normal result is followed by a later conflicting result. Is the first witness still sufficient, or does the later event invalidate it?
- **Identity:** A reviewer corrects an invoice and a second reviewer approves it. Is this a replacement, a new installment, or an already settled obligation?
- **Independence:** Three monitors share one upstream source. Who can establish that the source is current, and what happens if it is unavailable?

Freeze those answers and expected verdicts before testing a second policy or a real review workflow. Keep reconstructed facts separate from counterfactual branches: an alternative replay is evidence about a possible response, not a recovered historical fact.
