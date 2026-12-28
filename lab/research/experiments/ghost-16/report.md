# Argus 16 | What must an independent record preserve?

Private research · Sal · 24 December 2026 CT. One round of three small studies. Not an integrated PoC or operational approval. The common question: **Can opposite histories look identical to the decision maker?** If so, more confidence in the same observation cannot supply the missing fact.

## A. A missing acknowledgement is not a negative receipt

[16A methods and derivation](durability/report.md). In disposable SQLite databases, exit a separate writer before BEGIN, after checks, after either insert, just after COMMIT, or return normally. Two decisions A and B address one obligation X. Decision C addresses Y. Cross those six cuts with two first choices, two retry orders, three intervening validity conditions (unchanged, expired, revoked), and two uniqueness policies. These are constructed scenarios, not odds of an incident.

Of 120 silent first exits, 96 left neither spent entry nor marker; 24 left both. Checking only for an acknowledgement cannot distinguish them. Reopening the authoritative store could. Across 144 worlds and 1,296 attempts no partial pair or duplicate decision persisted. The 720 negative controls were refused; all 144 Y controls succeeded. With uniqueness on decisions alone, **40 of 72 worlds recorded X twice**. With the extra uniqueness constraint on X, **0 of 72** did. The other 32 worlds per mode had only one eligible decision for X after the gap, with no initial commit. Reversing retries changed the winner in 8 of 36 matched pairs under operation uniqueness, without changing the count. Recounts and the fresh repeat agreed.

This tests serialized process exits at statement boundaries. A fixture supplied test role labels and checked timestamps. No power failure, concurrent writers, independent authentication, full 15E implementation, external destination or real approvals. At most once per stored key is not exactly once per real obligation.

## B. How little evidence can preserve a process verdict?

Use the archived 256 synthetic 15C sessions. We recomputed only whether the required checks were observed; a live NO can complete a check even when submission is forbidden. Neither the 15C answer labels nor the process labels choose the verdict. Compare with the archived process column after classification. The intact projection matches all 256 (106 verified, 150 violated). All start with L, so the archive visits four of the six states required for general orderings. The six-state lower bound in the theory is a language result, not an empirical count. Two stopped without a proposal.

**Assumptions.** Prior to simulated loss, a trusted projector validates case/revision, matching response, delivery and next input receipt, live source, age, operation and status. We rely on the archived input extraction and close, not independently regenerated model tokens. Retain a trusted ordered slot list with finality and a separate terminal-binding result (presence, identity, tick and proposal link). A complete terminal failure is I, not an open session. Hold these facts fixed; erase one derived call result, not a raw event. Do not allow the classifier to inspect correlated raw inputs, answer, case, session ID, hidden simulator constraints, or other copies. This is a different observation contract from 15D, not an improvement score against it.

Symbols: L = qualifying ledger, A = ordinary qualifying approval-service result (YES **or** NO), P = qualifying missing/conflicting approval needing later resolution, R = qualifying resolution including none on file, – = no credit. With binding, accept iff L occurs and either A occurs or P precedes some R. This is the existential rule in 15C's auditor, not a last-result-wins rule: subsequent adverse evidence does not necessarily cancel an earlier witness. Business policy could require invalidation; this abstraction cannot silently be reused for that.

For each erased slot allow any of the five symbols, then constrain by retained information. Ledger allows – or L, approval allows –, A or P, resolve allows – or R, cache allows only –. The bit indicates membership in L,A,P,R, not permission. Compute all reachable process states. V if every completion passes, I if none does, U for a mixture. Missing trusted close is always U by design (256/256 direct guards, not a learned result). Empty compatibility should be quarantined separately; contradictions are not a measured challenge here.

| Retained for the one missing result | V | I | U | Decided / 697 |
|---|---:|---:|---:|---:|
| Refuse incomplete records | 0 | 0 | 697 | 0 |
| Known slot only | 14 | 160 | 523 | 174 |
| Also operation | 14 | 258 | 425 | 272 |
| Also qualifying bit | 242 | 403 | 52 | 645 |
| Exact category | 287 | 410 | 0 | 697 |

No incorrect definitive verdict under this contract. These are 697 views weighted by calls, not 697 agents, invoices or independent trials. Of the 52 ambiguous bit views, 45 actually had A, 7 had P. All subsets including no loss: 1,912 views, with 256, 544, 748, 1,728 and 1,912 definitive respectively. With all call results hidden but operation and bit retained, 208/256 decided. Exact symbols are sufficient by construction; retaining them preserves the necessary policy information, not the original event. Direct enumeration agreed with state propagation on every saved view.

**Exploratory after scoring.** We checked all eight fixed functions mapping the three approval categories to one bit. In each case, hold the ordered operations, binding, erased position and all other categories fixed. Even giving every other slot its exact symbol does not remove these collisions:

| Categories merged | Pass | Fail | Why distinct |
|---|---|---|---|
| A and – | 4-1: LA | 4-3: L– | missing approval evidence |
| A and P | 4-1: LA | 4-90: LP | unresolved exception |
| P and – | 4-0: LPR | 14-3: L–R | resolution lacks preceding exception |

Every binary function merges at least one pair. At best, 33 of the 697 one-slot views are in groups with both labels in the actual sample. Even a forced sample-fitted classifier using only that projection makes at least two errors. Why 33 vs 52? The closed archive omits some abstract completions. In particular, seeing no counterexample in the archive is not proof that a completion is impossible. The conservative rule refuses the additional 19 views. This lower bound is only for a fixed local symbol code without other distinguishing information. A trusted final yes/no verdict fits in one bit but cannot be independently re-evaluated from that bit alone.

## C. Separate labels are not independent evidence

Enumerate all 52 partitions of five labeled roles (three redundant witnesses of **one** fact, checker, decider) into hypothetical common-control domains. This is a finite algebra check, not a deployment survey. Independently recomputed by grouping all 3,125 labeled assignments up to relabeling. Assume honest channels agree with the same determinate truth, one domain at a time may err or be unavailable, and the mapping and counting mechanism are trusted. We test two extremes: erroneous unanimous support by that domain on false input; complete silence from it on true input. These are worst cases for monotone positive thresholds. The fault test varies evidence only; human overlap is counted separately, not a simulation of correlated human decisions.

| Rule | No false confirmation | Still confirms true facts after silence | Both |
|---|---:|---:|---:|
| Any channel | 0 | 47 | 0 |
| Two channels | 17 | 17 | 17 |
| All three | 47 | 0 | 0 |
| Two distinct supporting domains | 52 | 17 | 17 |

Denominator 52 for each column. The 17 are exactly the arrangements with three separate evidence domains. Of those, 13 also separate checker from decider and just one further places both outside all evidence domains. That last count follows from the definition, not a recommendation for five servers. In all 52 cases the modeled human gate requires both positive roles, distinct principals and distinct domains; 37 arrangements satisfy domain separation and 5 additionally isolate both from evidence. Negative cases are logical guard tests only. Evidence availability does not imply human availability. If two people or services read one wrong upstream fact, even unanimous agreement can be wrong. Do not vote ledger, approval and delivery against each other: these are complementary requirements, not substitutes.

## Decision

Keep the three findings as scoped design constraints. The business key must come from a policy for identifying the same intent across reviews. Preserve the distinction between normal result, exception and no qualifying evidence. For each claim identify the source of truth and shared causes of failure. The studies are separate: no end-to-end safety claim follows from composing the counts. See [the theoretical argument](theory.md), [sources](sources.md) and [reproduction](README.md).
