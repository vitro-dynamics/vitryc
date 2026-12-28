# Vitryc 0.12 · The math is a contract for what follows from evidence

**An agent can propose a claim. It cannot make that claim true by repeating it.** Vitryc should tell a downstream system which conclusion is justified, under which assumptions, and when it must refuse to decide. This is not a universal truth detector.

## 1. Separate the claims

For a $30 refund these are different propositions:

| Question | Appropriate evidence | What it does not establish |
| --- | --- | --- |
| Is this the expected caller for this exact request? | Independent identity service, live authenticated channel and broker challenge | Authority to issue money |
| Is this exact action authorized? | Independent policy authority, checking scope, history, limits and applicable revision | Money was issued |
| Did the processor record a refund? | Processor-side record, stable effect ID and status | Authorization, or receipt by the customer's bank |
| Was there **only one** refund? | Complete scoped authoritative history, deduplicated by effect ID | Completeness if the source itself is unreliable |

The **guard** addresses only the first two propositions and local one-use accounting. [Version 0.13](Trust-lifecycle.md) adds a separate simulated executor, signed outcomes, and historical playback. [Experiment 71](Value.md) addresses a different, retrospective policy decision. A valid pre-action decision cannot be substituted for an execution receipt. A later successful receipt cannot retroactively confer permission.

## 2. Rule of inference

Fix an independently chosen contract K: scope, trustworthy sources for each proposition, meanings of fields, coverage, observation cutoffs and decision predicate P. Let W(K,E) be the histories compatible with K and the accepted evidence E. For this model:

```
no compatible histories           → inconsistent; do not grant
P true in every compatible history → established
P false in every such history      → refuted
both true and false remain possible → unknown
```

The empty case is tested first: contradictory premises cannot justify arbitrary permissions. In the two-witness implementation only one current statement per role is accepted, malformed evidence is rejected before evaluation, and the model assumes each authority supplies a single current, non-equivocating answer. It is not a general detector of withheld conflicting evidence. This exact truth rule is for the declared model; other Vitryc workflows can conservatively defer rather than enumerate histories.

For the guard let I mean the identity witness confirms the requester for this exact broker action, and A mean the approval authority permits that action. The claim is **P = I ∧ A**. The entire model has four worlds: (0,0), (0,1), (1,0), (1,1). A valid yes or no fixes only the corresponding bit. A missing or unusable statement leaves that bit free.

Example: identity yes, approval unavailable. Worlds (1,0) and (1,1) both remain possible. They disagree about P. A verifier that sees only this evidence and an identical agent narrative in both worlds must produce the same response in both. A definitive answer would therefore be wrong in at least one world. **Unknown is the strongest sound answer, not a probability or a low confidence score.** A valid no from either role is enough to refute the conjunction even if the other is unknown.

### Why this limits self-certification

Write the decision as D(request, verified statements, clock, ledger). For any two agent narratives m and m′, the broker discards both before deciding. Holding those four trusted inputs fixed, D is identical. This follows from the input boundary, not from the number of examples we ran. Changing the proposed action is different: a different amount, principal or destination requires matching independent evidence for the new scope. If the identity service simply signs an agent-supplied name, the evidence assumption fails.

### Why a fresh permit needs more than proof

```
permit = established(I ∧ A) AND request_live
         AND unused(tenant, request_id) AND unused(tenant, challenge)
```

The new permit is inserted in the same SQLite write transaction as the two uniqueness checks. Unique constraints cover both pairs. A competing caller must observe the prior commit or fail; the CLI emits a permit only after commit. By induction over committed inserts, each pair appears at most once in this intact ledger. That is **at most one local permit**, not exactly-once external execution. A crash after commit can leave no action taken. A new request ID and challenge for the same business event are not deduplicated here. A real destination must enforce its own idempotency and cumulative limits.

## 3. What was tested

[Pre-run protocol](Guard-plan.md) · [reference model](../vitryc/authorization/trust.py) · [broker](../vitryc/authorization/guard.py) · [results](../reports/trust-72.json) · [integration tests](../tests/authorization/test_guard.py)

Experiment 72 compares a direct conjunction against a separate compatible-worlds enumeration. Seven abstract states per role × live/not live × spent/unspent request ID × spent/unspent challenge = **392 configurations**. Exactly one combination permits; the others produced 13 denies, 84 holds and 294 already-spent results. Zero unsupported or missed permits, zero label disagreements. Four text variants per state (1,568 projections) illustrate the discarded narrative field, not 1,568 independent authentication attempts. The abstract model treats an invalid witness as no support; in the actual CLI a malformed document or failed signature ends the command with an error before decision. Neither path grants. Equivalent two-source rules should agree, not lose.

The host tests use temporary signing identities and the system OpenSSH implementation. They check role separation, exact field matching, missing and denied evidence, request and statement expiry, repeat submissions, CLI exit codes and four contenders for a single request. These are functional checks; no external identity provider or payment processor participated.

## 4. Reproduce without live credentials

```sh
# From an extracted source tree on a trusted workstation with Python and recent OpenSSH:
python3 -B run.py experiment72
PYTHONPATH=. python3 -B examples/trust_gate.py
python3 -B -m unittest discover -s tests -p test_guard.py
```

The demonstration creates two disposable key pairs in one temporary directory. That simulates role separation for testing; it is not operational independence. No real money moves. The container runs the finite model; host-only signature checks require `ssh-keygen -Y sign` and `-Y verify`.

For an isolated integration test the **operator**, not the agent, pins two dedicated OpenSSH Ed25519 public keys in a new private directory. A trusted broker supplies all paths and arguments:

```sh
vitryc guard-init ./private-guard --identity-key identity.pub --approval-key approval.pub
vitryc guard ./private-guard request.json --identity identity.json --approval approval.json
```

The broker fixes the request: `tenant`, `principal`, `operation` (`refund`), `request_id`, `order`, `destination`, `amount_minor` (positive integer), `currency`, `policy` (immutable revision ID), `challenge` (fresh broker-generated 32 random bytes as lower-case hex), `issued` and `expires`. The broker must get the expected principal and live channel binding independently, not accept them as facts from the requester. Use the [example](../examples/trust_gate.py) for exact serialization. Each role supplies `role`, `action` (the full identical request), `decision` (`yes` or `no`), `issued`, `expires` in its own JSON, plus a detached OpenSSH signature at `FILE.sig`. Namespaces are `argus-refund-v1-identity` and `argus-refund-v1-approval`. Time is UTC epoch seconds. Each validity interval is at most 300 seconds, inclusive start and exclusive end. Statements cannot predate the request. All three intervals must be live at the decision instant. The guard verifies exact signed bytes and compares validated typed fields, not JSON formatting.

Only a fresh `guard` result with exit **0** and `decision: permit` from the broker's own trusted invocation qualifies. Exit **1** deny, **2** error, **3** hold, **4** spent. Block on any other output, timeout or absence. Never execute an agent-resubmitted result. Only act on the returned bound action, not another request read later from disk. The result is not a transferable authorization token. `guard-init` success is not a permit. No action is actually executed here.

## 5. Preconditions outside the math

- The identity issuer authenticates the live caller and binds the challenge to that caller and channel. This lab does not perform that authentication. The policy authority checks real limits, correct order, payee, origin, policy version and any required reservation. Two different keys do not prove that two organizations are independent.
- Each witness must remain authoritative throughout its short validity window. Revocation checking, policy updates during execution and cross-request balance reservations are not implemented. Do not treat an old positive statement as sufficient when this assumption fails.
- Keep signing keys, policy, broker, ledger, clock, trusted executable path and execution credentials outside the agent's control. Use one persistent ledger per trust domain. It is deliberately **separate** from the review journal and is not covered by project backup/restore. Never reset, clone or roll back the ledger to issue another permit. Retain signed originals independently. Version 0.12 stored actions and digests only. Starting with 0.13 the separate guard ledger also stores signed inputs for new decisions; keep it private.
- The executor must exclusively enforce the decision and recheck freshness immediately before use. If an agent can directly call the processor or choose its own witnesses, Vitryc cannot prevent the action. This release implements a local decision, not production mediation, key lifecycle, a provider integration or settlement verification.
