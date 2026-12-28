# 16A | Did the marker survive a silent exit?

Private synthetic research · 24 Dec 2026 CT · No PoC, humans, external effects or live authority. All frozen checks passed. This tests the final local write boundary, not an end-to-end approval system.

**Silence did not identify the outcome.** Of 120 first attempts without a reply, 96 left nothing and 24 already had a durable marker when reopened. In those 24, a retry of that same decision returned history, not a second marker. A different valid decision could still produce a second marker for the same business operation under decision-only uniqueness. Adding a unique operation key prevented that outcome in every matched case.

## What changed from 15E

15E's in-memory machine protected one challenge while the process lived. Here a test fixture supplies already-recorded check and assent information. Each temporary database is its own namespace: A and B are distinct challenges for operation X; C concerns Y. X is stable across review cycles by construction. It does not depend on the challenge or attempt. SQLite stores the mapping and test records; the requester supplies only the decision ID. There is no verification that real business requests would receive the right key.

Each writer is a separate forked process with a newly opened connection. The parent has closed its connections before fork. A writer exits at a named statement boundary without cleanup, or closes normally and replies. Test diagnostics and reply bytes have separate tags on one pipe. A diagnostic is not a reply and isn't used to reconcile. After exit, the parent opens the file afresh, checks integrity and foreign keys, and reads both tables plus preconditions. The saved marker pairs allow lookup by decision and operation. The writer checks for existing decision history; a different decision colliding on operation gets “occupied,” not credit for the first decision. A writer lost mid-transaction is tested by actual process exit, not a manually requested rollback.

## Local argument

Let T map each decision d to its recorded operation k, assigned test principals and authorization data. Let S be spent decisions and M the set of persisted (d,k) markers. With no deletions or key reuse, start with both empty. Require:

1. S = domain(M), and each marker has k = T(d).k.
2. For each d there is at most one marker. In the stronger mode, for each k there is also at most one marker.
3. Each addition has a positive precondition **at its write transaction**, not necessarily at later inspection.

Under BEGIN IMMEDIATE the writer first checks for a historical decision. Otherwise it requires fixed, distinct test-review and test-assent labels, 0 ≤ review < assent ≤ current tick ≤ deadline and no revocation. It reads k from that record, inserts d into spent and (d,k) into marker, then commits once. The tables enforce decision uniqueness and binding by keys; only the stronger mode adds UNIQUE(k) on non-null marker keys. If that insert conflicts, rollback removes the tentative spent insertion too.

Assume SQLite serializes writers and recovers each such transaction as all or nothing, the fixture mapping is immutable, and only the specified transitions write these tables. A denial, history lookup, rollback or precommit exit preserves S,M. A successful commit extends both by the matching pair; the keys exclude any forbidden duplicate. Clock or revocation updates change neither table. By induction these transitions preserve 1–3. The equality in (1) relies on the writer protocol, not foreign keys alone. An acknowledgement is a separate event after commit, with no ledger transition. Exiting just before versus just after commit yields the same caller observation (no reply), yet opposite durable states. No function of that observation alone can always classify the commit. This argument assumes a readable authoritative store; it says nothing about recovery if that store is unavailable.

The decision-only implication fails already at M = {(A,X),(B,X)}. Conversely, operation uniqueness cannot merge one real intent mistakenly assigned two different keys, and can suppress legitimate work assigned one key. It is not a semantic identity test.

## Measurements per pass

2 schemas × 2 initial choices × 2 retry orders × 6 exits × 3 gap conditions = **144 fresh worlds**. Each had 9 writer processes (initial, both A/B in chosen order, C, five negative controls), hence **1,296 attempts** and **1,584 snapshots** (before, after initial, after gap, after eight recovery submissions).

| First exit | Worlds | Both spent and marker present | Reply received |
|---|---:|---:|---:|
| Before BEGIN | 24 | 0 | 0 |
| After successful checks | 24 | 0 | 0 |
| After spent insert | 24 | 0 | 0 |
| After marker insert, before commit | 24 | 0 | 0 |
| After commit, before reply | 24 | 24 | 0 |
| Normal | 24 | 24 | 24 |

No partial state or repeated decision marker. The gap either kept state unchanged, advanced the tick past the first decision's deadline, or revoked it. **Of 96 invalidated first decisions, 64 unused were refused and 32 already committed returned history**. No history response conferred new authority. All 144 Y controls added one marker each. Stale, revoked, absent assent, same-role and reversed-order controls each failed closed 144/144 times (720 total) on otherwise unoccupied keys.

| Mode (72 worlds each) | One X | Two X | Occupied, spent rolled back | Final markers incl. Y |
|---|---:|---:|---:|---:|
| Decision only | 32 | 40 | 0 | 184 |
| Also operation | 72 | 0 | 40 | 144 |

Derivation per mode: 2 committed cuts × 3 gaps × 4 first/order combinations = 24 worlds with an initial X and another eligible decision. Four noncommitted cuts × unchanged gap × 4 combinations = 16 more with both eligible. The other 32 have just one eligible X. Thus the decision control yields 40 extra markers; the stronger mode instead rolls back 40 spent inserts. The two columns of 40 correspond to the same cases.

In the stronger mode, swapping AB ↔ BA while holding everything else fixed changed the winner in **8/36 pairs**: precisely the unchanged, initially uncommitted cases. The initial commit stood in 12 pairs; in 16 only the other decision remained eligible. A and B each won 36 worlds. This is scripted order diversity, not concurrency or fairness.

[Protocol](protocol.md) and writer/recount hashes frozen before execution. No deviations or source fixes. A second pass gave byte-identical uncompressed traces; separate [recount](recount.py) matched every saved prefix in both. [Pair breakdown](pairs.py) was added after the runs as descriptive analysis. These are correlated deterministic checks, not independent replication or estimated field failure rates. See [reproduction](README.md) and [counts](results.json).

## Boundary

One Linux host, single file per world, serialized attempts, rollback journal DELETE, synchronous FULL. No cut inside COMMIT, hardware or power failure, database loss, simultaneous contention, external delivery, distributed exactly-once, liveness or availability test. Precommit exits need not force dirty pages to disk. Test role labels and ordered timestamps are seeded by one harness, not human actions, authenticated identities or independent channels. This does not carry over the full 15E evidence, invalidation, typed binding, uncertainty or terminal-lock semantics. No operational permission follows.
