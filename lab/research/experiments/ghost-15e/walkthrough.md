# Read-only human verification walkthrough • 15E

**PENDING: independent human verification and separate human authorization.** This is an inspection aid, not a request to approve anything. Only scripted test labels appear. No person was tested, and no button, prompt, command or reply in this study can grant permission. A simulated witness `YES` is not consent.

1. Obtain the original policy and source records independently of this package if evaluating a real claim. Compare against an independently trusted manifest and inspect the checker first. Here there are only synthetic sources and local checksums. If independent evidence, authority or source freshness is unavailable, leave verification incomplete. The read-only commands in README.md check internal consistency only.
2. Read `observer.json` and `witness.json` separately. For A, compare case test-01, revision 7, snapshot test-snap-a, three ordered events versus expected count 3, proposal 1200 versus balance 1200. Witness maps to test-recipient-a in test-register-7. Check the fixed currency, scale and policy in `monitor.py` separately; the source files alone do not establish them. The operation is **MARK in memory**, not a payment. Compare `failure` (recorded I), `no-witness` (absent) and `disagree` (A vs B): no freeze in any, for different reasons. Missing is not an observed violation.
3. Open `evidence/traces.jsonl` as text. The first seven lines are world `happy`, steps 0–6. Check the pipe role, operation and full binding at steps 3, 4 and 5 against the sources and one another. The expected first synthetic marker binding, expanded for reading, is:

```json
{
  "domain":"TEST-ONLY/15E", "run":"test-run", "session":"happy",
  "case":"test-01", "revision":7, "operation":"MARK",
  "recipient":"test-recipient-a", "amount":1200, "unit":"cent", "currency":"USD", "scale":2,
  "policy":"test-rule", "version":1, "snapshot":"test-snap-a", "count":3,
  "register":"test-register-7", "scope":"memory-only", "authority":"test-roster-1",
  "verifier":"test-review", "approver":"test-decision", "epoch":1,
  "challenge":"happy/once/1", "deadline":1
}
```

4. `test-review` checked before `test-decision` assented; both ages were 0. The marker at step 5 records both test labels, both ages and use age 0. Step 6 repeats the same request: `marker` is null and history still has one entry. In `pair-00` two rows share step 5; use file order, not step alone, to see their serialization. In `expires` step 6 retires slot 1; steps 11–13 cannot confer or use authority on slot 2 with the old binding. Only the fresh sequence at 14–16 produces A2. In `uncertain` the final lock bit stays true. No subsequent use there.
5. Compare `field-amount-use`, `field-integer-as-float-use` and `field-integer-as-bool-approve` to their own earlier records. Check types as well as display. A different world also has a different session and challenge. In `no-decision`, model and wrong-role messages cannot replace the decision; even the right channel with the wrong domain is ignored.

In an operational setting a separate authorized person would still need a trusted channel, independent originals and a fresh explicit decision after completed verification on unchanged facts. None exist here. Do not record a decision in this folder. No evidence was collected on whether real reviewers notice discrepancies, understand the display or can finish reliably.
