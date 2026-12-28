# 15E • Can the same test decision leave two markers?

24 December 2026 CT · Private · Automated checks passed. **Human verification: PENDING. Human authorization: PENDING.** No real approvals, permissions, transactions or external actions. No model was run.

**No, within the checked machine.** A second request using the same challenge could not add a second marker. In the local program, even with two requests already queued, only the first processed request added a marker. A fresh review cycle can independently authorize another marker, including for the same synthetic facts. The protected unit is the decision, **not** the business case.

15D supplied a conditional control argument and a replay, not a working use boundary. Here a separate local process owns the only marker table, with the spent record and the marker committed together. The automated study checks the control rule after evidence is supplied. It does not rerun 15D, establish the authenticity of its records, or turn its candidates into permissions.

## Evidence

| Check | Observed result per run |
|---|---|
| Exhaustive abstract exploration | 462 reachable states × 42 input letters = **19,404 edges**; 16,313 self-loops, 80 marker-producing edges; zero invariant failures |
| Separate implementation vs spec | **898/898** consecutive post-state and emitted-marker comparisons agreed in 124 scripted worlds; **118 distinct state/letter edges** sampled, not implementation-wide coverage |
| Typed binding | **75/75** single-change worlds blocked without a protected effect: 23 fields plus two numeric type substitutions, each at verification, decision and use |
| Marker accounting | 168 requests, **36 markers**, 132 without an addition. Final totals: 89 worlds with zero, 34 with one, one with two distinct decisions |
| Two queued requests | **16/16** fresh worlds had one marker for two submissions. The first lane won all 16; these are repeated checks under the same observed order, not schedule diversity |
| Independent count and repeat | Standalone file replay passed. Fresh local run produced byte-identical graph, traces and results. Same fixtures, author, machine and code, not independent replication |

The 124 worlds comprise 33 control scenarios, 75 single changes and 16 pairs. Counts overlap across table rows. The 80 graph edges are possible transitions, not observed uses or an error-rate denominator. The longest shortest path was 15 steps; exploration ended at closure, not at a depth cutoff. All frozen gates passed on the first run. No source corrections after the methods freeze.

## Exact machine and checks

[spec.py](spec.py) is the executable labelled transition system; [evidence/graph.json](evidence/graph.json) is its full enumerated form. Each world begins with no evidence, no cycle and no markers. One case, two eligible snapshots A/B, observation I (recorded failed process) or missing, and a separately supplied witness A/B or missing. Incomplete or conflicting evidence cannot freeze. The observation and witness must agree; the model input is a protected-state self-loop. These are abstract inputs, not a proof about every text parser or every possible source record.

The binding symbol (e.g. A1) stands for an exact current snapshot and review slot within one world. The two assigned test roles are fixed, not chosen by a message. Only a successful check followed in transition order by the other role's explicit assent on that same binding permits use. Same-age transitions still have distinct order. Age starts at freeze, deadline 1 inclusive; a second tick retires the cycle even if the decision was recent. Before freeze, ticks have no effect. Repeated matching records do not refresh the deadline. Wrong role, domain, target or order cannot supply a missing positive record.

A matching incomplete check, rejection or withdrawal, changed or lost frozen evidence, expiry or dependency invalidation clears both sources and retires the slot. The triggering change is discarded: both closes must be supplied again. Reversion does not restore the retired challenge. A successful use also retires the slot. Slot 3 is exhausted; uncertain outcome locks the world permanently, preserving existing markers. Missing evidence can be supplied; uncertain outcome cannot be cleared in this study. There is no clock rollback, recovery or fairness model.

[check.py](check.py) explores every successor from every reachable state, including refusals. It checks state validity, positive record origins and ordering, noninterference of model and wrong-channel inputs, invalidation and slot monotonicity, lock persistence, and exact append iff a matching eligible use occurs. History contains increasing distinct slots and ordered ages. Explicit paths reach A/B in each slot, last-tick use, two distinct uses, and refusals after expiration and after consumption. This establishes the checked properties for this finite graph under its transition semantics, **not** a general proof about the Python implementation, real approval systems or 15D's full premises.

## What actually ran

* [monitor.py](monitor.py) runs in its own spawned OS process. Eight other spawned workers have separate one-way pipes into it: model placeholder, observer, witness, clock/control, test verifier, test approver and two requesters. The monitor selects the channel by pipe, not message role. The parent coordinates all fixtures, waits for queue acknowledgments and triggers dispatch. For pairs both requests were waiting before dispatch. The monitor handles one at a time; no external sink call can intervene. It replaces one immutable ledger value containing both retirement and marker; the marker history itself records spent challenges. Evidence logs are copies, not additional uses.
* Observer and witness read different synthetic files. The monitor checks verdict, event shape, count, snapshot, case, revision, positive amount and witness status. It recomputes the binding from stored inputs, using exact compact sorted ASCII JSON bytes in a fixed string/integer vocabulary. No digest equality or free-text permission. The 23 fields include scope, versioned facts, assigned roles, deadline and challenge; see the full first marker in [the walkthrough](walkthrough.md). Numeric controls include `1200.0` versus `1200` and `true` versus `1`. This tests typed fixtures, not arbitrary wire formats. The witness provides an independently required input, **not** independent institutional control or a demonstrated live measurement.
* [run.py](run.py) compares every step to the spec, including refusals, comparing the full abstract projection and any emitted marker with concrete fields and identities. [fixtures.py](fixtures.py) also supplies scenario-level expected marker sequences. [recount.py](recount.py) imports none of these modules: it traverses the saved graph, checks edge and history constraints, replays recorded prefixes, checks role/order/binding and field changes and reconciles counts. It relies on the same saved graph, labels and fixtures; it does not independently derive the policy from original business records.

## Limits that matter

Actual process and pipe separation is **not** a security boundary against the common user, launcher or host. One trusted coordinator drives both test roles; no identity proof, human independence, live authority lookup or separate administrative domains. Snapshot references are fixed fixture identifiers, not independently authenticated evidence. A/B are prescribed values, I is supplied, and missing evidence is explicit. The control channel must deliver relevant changes, revocations and ticks in order. There is no live register, implicit wall-clock expiry, or guarantee of external completeness. No claim that a checker understands a record or that a person could use this workflow reliably.

The sink is volatile and local. A restart loses its entire state; no durable uniqueness, cross-run replay protection, crash consistency, external exactly-once delivery, availability guarantee or general concurrent correctness was tested. Terminal uncertainty was a scripted input, not an induced failure. No study of usability, comprehension, fatigue, error rates or time to review. No operational release or authorization follows. **Stop at the automated boundary.**

[Protocol](protocol.md) · [Reproduction](README.md) · [Read-only walkthrough](walkthrough.md) · [Results](evidence/results.json) · [Recount](recount.log) · [Repeat](repeat.log)
