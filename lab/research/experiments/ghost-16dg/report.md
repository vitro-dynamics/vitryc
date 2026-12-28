# 16D–G | How much of a process can a small monitor preserve?

Private · Sal · 24 Dec 2026. Four ordered offline tests, not a PoC. [Plan](plan.md) and per-script digests were recorded locally before scoring. All results are deterministic checks under stated assumptions, not field estimates. No new model runs, people, credentials or external effects.

## D — Composition does not eliminate state growth

Address one event to one of k independent copies of the 16B ledger/check predicate. Each has six states, including two reached only if the approval step can come before the ledger. Accept when all accept. Separately, broadcast one event to every copy, all initialized equally. Compare an explicit table to a factored transition for every reachable edge; minimize by refining acceptance classes until their successor classes stabilize.

| Copies | Addressed reachable = minimal | Edges checked | Broadcast reachable = minimal |
|---|---:|---:|---:|
| 1 | 6 | 30 | 6 |
| 2 | 36 | 360 | 6 |
| 3 | 216 | 3,240 | 6 |
| 4 | 1,296 | 25,920 | 6 |

No disagreement. For arbitrary k, independently route each component's reaching word to reach any tuple. Distinct tuples differ at some coordinate. Append a distinguishing continuation there (16B), then send LA to every other coordinate to force those to accept from any state. So every pair is distinguishable for conjunction: exactly 6^k. Under broadcast, equality persists and the single-copy lower bound applies. These extremes are not a performance benchmark for heterogeneous policies.

A live implementation need only store k small states and update the addressed component, optionally maintaining a count of unmet checks. That saves a precomputed table, not the number of possible configurations. With gaps, sets of local states alone can be insufficient. Possible truth pairs {(0,1),(1,0)} and {(0,0),(1,1)} have identical marginals. Conjunction is definitely false in the first and unknown in the second. Preserve shared constraints or conservatively abstain.

## E — A positive event can stop being sufficient

This is a separate rule for a fixed obligation, not a reinterpretation of the archived labels. L records an enduring ledger check. Y is a fresh grant; N, P and W mean denial, conflict and withdrawal. Each supersedes earlier authority. T advances one tick. At the endpoint, require L and a latest authority Y no more than one tick old. Explicit regrant is allowed. We tested all 55,987 strings of length zero through six, including histories unlikely in practice. Exactly 8,744 satisfy the rule.

| Endpoint rule | False positives | False negatives | Shortest witness |
|---|---:|---:|---|
| Ledger and ever Y | 13,642 | 0 | LYN |
| Ledger and any fresh Y | 12,456 | 0 | LYN |
| Ledger and latest Y ignoring age | 340 | 0 | LYTT |
| Ledger, latest Y and age in range | 0 | 0 | — |

Keep (ledger seen, latest authority or absent, ticks since it capped at two or absent). Induction: L only sets ledger, a new authority overwrites and resets age, T increments up to expiry and leaves absence alone. These are exactly the batch last-occurrence and suffix-count statistics. The proof is for this alphabet, explicit clock and policy only. LYW fails; LYWY passes due to the **second** Y. None is a real payment decision.

## F — The more complex strategy tied

Start from [16B views](../ghost-16/views.jsonl), retaining operation name and order, terminal binding and closure. Every missing category can be read exactly from a reserve for one unit. Keep all independent category possibilities per operation; do not assume this one sample is exhaustive. Stop once all completions agree. An unbound terminal proposal fails without further reads. The optimal worst-case number for a remaining observation Q is zero if settled, otherwise

    D(Q) = 1 + min_i max_{x in options(i)} D(Q with i = x).

This considers every useful first query and recurses on a strictly smaller problem. Ties choose the earliest index. Compare the resulting strategy against chronological stopping with the same inference, retrieving every missing entry, and the smallest retrospective certificate. The last knows what the answers will be and is not an online policy.

| Views | Fetch all | Chronological stop | Minimax | Hindsight |
|---|---:|---:|---:|---:|
| All 1,912 | 3,020 | 1,934 | 1,934 | 1,626 |
| 1,164 initially unresolved | 2,160 | 1,934 | 1,934 | 1,626 |
| 697 single erasures | 697 | 425 | 425 | 425 |

All decisions agreed with the archived process verdict. Checks are overlapping views, not independent observations. Both online methods tied on **every** view and in worst-case depth for each (sum 2,040). The 1,086 reads saved over fetching everything include 860 from already decidable views; the remaining 226 out of 2,160 are the savings in unresolved views. These are counts of symbol retrievals, not money, latency, or independent evidence acquisition. Equal costs, reserve availability, up to six calls and a ledger-first sample are strong limits. No reason here to ship the more complex search.

## G — Reconstruct the policy state, not the model

For all prefixes including the empty prefix, compare incremental updates with batch predicates based on symbol occurrence/order and last authority/age. Resume from each saved state and reprocess the suffix; require agreement with the terminal state. In the archive test the terminal binding flag is separately fixed, not known to the original prefix. Each archived state reflects only the process categories. No model, external service or original action is rerun.

| Streams | Prefix comparisons | Resumed to same final state | Mismatches |
|---|---:|---:|---:|
| 256 archive | 953 | 953 | 0 |
| 55,987 temporal | 380,713 | 380,713 | 0 |

A local fixture pins policy ID, stream identity, binding flag and exact indexed entries. It also pins each checkpoint with that stream and index. Every tested omission, adjacent duplicate, adjacent swap and changed policy ID failed admission. Substitution of a null checkpoint failed every saved digest comparison. Counts below are per generated test, not unique damaged histories. Replaying **without** checking the original positions and reference, some damaged streams kept the same final verdict:

| Change | Archived: verdict flips / tests | Temporal: flips / tests |
|---|---:|---:|
| Omit | 273 / 697 | 18,746 / 324,726 |
| Duplicate | 0 / 697 | 1,454 / 324,726 |
| Swap neighbors | 61 / 441 | 8,216 / 268,740 |
| Wrong policy ID | rejected 256 / 256 | rejected 55,987 / 55,987 |

Identical final verdicts cannot establish an intact record. Exact equality to a locally trusted original is a test control, not authentication, proof of initial capture or a way to recreate missing facts. The pins were constructed offline from complete streams, not issued by an independent authority. This does not validate a production checkpoint protocol. Given a deterministic transition function and matching initial state, policy and ordered event projections, replay equality follows by induction; a recovered prefix is equivalent only if it actually represents that prefix.

## Independent review and supplementary checks (after scoring)

Gemini 4 Neon independently reproduced the four main runs and identified important scope qualifications. The additional [sensitivity script](sensitivity.py) and [results](sensitivity.log) were produced afterward, not part of the frozen comparisons.

- E counts uniform strings, not events drawn from a business distribution. N, P and W all supersede a grant. Their different names multiply cases with the same consequence. The time monitor keeps descriptive detail; we do not claim minimality for its implementation.
- F has only six ordered operation shapes; all start with ledger. Of 1,164 unresolved views, 676 permit several equally good first reads in worst-case depth. Reversing just the tie preference at each step cost 1,732 reads (better than earliest on 255 views, worse on 53) with the same minimax bound. This was suggested after seeing results, not an independently validated policy. Of 2,160 missing symbols on unresolved views, 106 were forced by the operation alone. Earliest stopping saved 120 of the remaining 2,054 potentially informative reads. These are symbols, not bytes.
- G: only 11 distinct archived (word, binding) patterns, 21 distinct symbol prefixes, and 55,987 distinct temporal prefixes. These nested tests have no independent trial interpretation. 60 archive and 44,790 temporal swaps were between equal symbols. Original duplicate, swap and interior-omission controls failed on positions before checking the digest. Reindexing actual changes still rejected 1,775 archived and 873,402 temporal changes against local pins; swapping identical symbols after reindexing is indistinguishable and excluded. Separate session-ID and binding changes failed (512 and 111,974 controls). Flipping the ledger flag in an otherwise well-formed checkpoint changed the comparison digest at all 953 and 380,713 positions. This is a consistency check assuming trusted pins, not an independently administered recovery system.

## Disposition

Keep factored updates, explicit expiry and supersession, cheap chronological stopping, and separate replay verification. Reject claims of general state-space collapse, minimax savings over chronological stopping or proof of model reasoning. See [reproduction](README.md) and the consolidated thesis in the private review package.