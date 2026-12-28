# Vitryc 0.13 · Unified trust lifecycle

**A permit is not proof of completion.** This local lab links a [two-witness guard](Trust-contract.md), a simulated executor, a signed outcome and an approval correction to a single trust decision record. It can reproduce the original decision at its original time and independently reassess completion at each later step. No money moves, no payment credentials are used, and there is no live executor.

## See the sequence

Start the usual local service and open [Trust playback](http://127.0.0.1:8765/trust). Without an explicit ledger the page is a fictional illustration, never a verified record. Use **First**, **Next**, or a timeline step. **Inspect selected step in History** opens the existing graph inspector on the `completion` target. It includes the whole derived graph so you can change the knowledge cutoff. The timeline and downloads contain the request; use private storage.

| Step | New observation | Original decision | Authorization now | Processor now | Completion |
| --- | --- | --- | --- | --- | --- |
| 1 | Independent identity and approval | permit | established | unknown | unknown |
| 2 | Simulated execution matching the permit | permit | established | unknown | unknown |
| 3 | Signed processor success | permit | established | success | clear |
| 4 | Approval issuer corrects earlier grant to no | permit | refuted | success | violation |

Completion here means **the original decision permitted this request, identity and approval both hold under the selected knowledge, execution was simulated and the independent outcome reports success**. A failed, denied or already-spent decision does not establish that a payment occurred. A hold is unresolved. The correction is a statement about the original grant, not prospective revocation. It revises the approval node, not the original gate decision or processor outcome. Ordinal steps determine knowledge order, including multiple observations received within one second. The graph uses occurrence tick 0 for the fixed action; actual broker receipt seconds and signed observation times are preserved separately.

## Run the real signature path on a local host

Use the installed wheel or substitute `python3 -B run.py` for `vitryc` in the extracted source. Requires recent OpenSSH with `ssh-keygen -Y` and GraphQL installed to serve. The stock Compose image runs the illustration, not the host signature path. Use a trusted workstation, private working directory and new destinations.

```sh
umask 077
vitryc trust-demo demo-guard > summary.json
id=$(python3 -c 'import json; print(json.load(open("summary.json"))["decision_id"])')
checkpoint=$(python3 -c 'import json; print(json.load(open("summary.json"))["checkpoint"])')
vitryc playback demo-guard
vitryc playback demo-guard "$id" --step 3 > then.json
vitryc playback demo-guard "$id" --checkpoint "$checkpoint" > now.json
```

The demo creates three temporary signing identities. It first holds a request missing approval. A new decision then permits that request, records one local simulation, confirms the simulated outcome and corrects the approval. Temporary private keys are discarded. The guard directory stores enough signed input to replay without those private keys. The demo simulates distinct authorities; it does not establish real organizational independence. The `held_id` and `decision_id` in `summary.json` are separate decisions for one request.

```sh
vitryc init review
for step in 1 2 3 4; do
  vitryc --project review playback demo-guard "$id" --step "$step" --publish > "review-step-$step.json"
done
vitryc --project review doctor
vitryc access-init local-access jo:viewer
vitryc --project review serve --guard-ledger demo-guard --accounts local-access/accounts.json --read-only
```

Open `/trust` on the local service using the generated account. **Ledger** mode is explicit and never falls back to a demo on error. `GET /trust-decisions` indexes the newest 100 decisions; `POST /trust-replay` accepts only `{"decision_id":"..."}`. The guard has no HTTP mutation endpoints. Both routes inherit server access checks; all accounts can read the configured ledger. Never expose this loopback Basic-auth lab as a shared network service. No account file is necessary for the built-in sample.

`--publish` means **copy a projection into the named local review project**, not a network operation. One invocation saves one cumulative graph; identical retries are idempotent. The example saves four versions for comparison. A conflicting or ahead graph cannot be rolled back. The review copy is a generic `dag-v1` graph, run `trust:<id>`, target `completion`, `at=0`, `known=step`. As with other generic graphs, Investigations does not assume an authoritative root. Its notes, exports and project backups are separate from the authoritative guard database. Saving or editing a graph in History cannot issue or consume a permit. Do not accept a copied graph, browser download, CLI replay result or exit code from playback as permission to act.

## Operator interface and evidence formats

For a separate controlled test, configure the two existing role keys and a **third, distinct** processor public key up front. Only the broker supplies paths. The issuer of an approval is responsible for actual business policy and scope, not Vitryc. The simulator records an exact copy of the committed action and cannot accept a replacement amount, destination or request file.

```sh
vitryc guard-init private-guard --identity-key identity.pub --approval-key approval.pub --processor-key processor.pub
vitryc guard private-guard request.json --identity identity.json --approval approval.json
# Use the ID printed by that guard invocation only; the following steps never issue a new permit.
vitryc simulate private-guard DECISION_ID
vitryc observe private-guard DECISION_ID processor.json
vitryc observe private-guard DECISION_ID correction.json
vitryc playback private-guard DECISION_ID
```

- `guard` keeps its existing exit semantics. It now commits a decision ID and step-1 checkpoint atomically with the permit, or records the well-formed hold/deny/spent. Invalid signatures and invalid input fail before a decision is recorded. Recording a permit consumes the request ID and challenge. The simulator is a **lab-only continuation**, not another real authorization or a separate allowance to call a processor.
- `simulate` re-verifies the stored statements and permit. It requires a permit at step 1 only, a monotonic clock and still-live action and witness windows. An earlier correction prevents simulation. A SQLite write lock and unique step key serialize competing attempts. The committed local event **is** the simulation; there is no external side effect to coordinate.
- `observe` expects the exact signed JSON file plus `FILE.sig` and verifies with OpenSSH. The common fields are `decision_id`, `kind`, `action` (full typed request), `observed_at` (epoch seconds) and `revision` (strictly increasing from 1 per kind, no gaps). The statement must concern this decision, and cannot report future knowledge or predate the relevant action. A late observation is allowed after permit expiration.
- `kind: outcome` adds `effect_id` and `outcome: success|failure`, signed by the processor in namespace `argus-refund-v1-outcome`. Only after simulated execution. Only revisions to the same effect ID; a second effect is not silently merged. Escalate source conflicts separately. `kind: correction` adds `approval: no`, signed by the approval key in namespace `argus-refund-v1-correction`. Only one negative correction; no automatic reauthorization. See [example construction](../vitryc/authorization/lifecycle_demo.py). Maximum 32 steps, reserving space for one correction. Each input and detached signature is limited to 64 KiB.

## Replay integrity and boundaries

The authoritative store is `guard.sqlite3` inside the private guard directory. Signed input bytes and detached signatures, public pins, exact request, prior-use flags, decision time, guard rule ID `refund-guard-v1`, policy revision string and decision are retained. Each appended step extends a per-decision SHA-256 chain. Review runs recheck signatures, bindings, as-of eligibility, permission, permit correspondence and observation sequence. Unknown rule IDs or changed pins fail closed; v1 code must remain available for old records. The broker does **not** archive the issuer's entire external policy implementation or reevaluate whether it was correctly applied. It replays the recorded statements, with authority, completeness, identity and trusted clock assumptions intact.

Keep checkpoints separately under an independent custodian. Compare a retained digest at the same step with `--checkpoint` and optionally `--step`. `--step` verifies just that prefix. An unanchored local digest does not prove immutability against a file owner or reveal a lost suffix. SQLite guards prevent ordinary in-place mutation of steps, not database replacement. Never reset, clone or restore an old guard ledger into active use to recover a spent permit. Protect the guard directory and the separate signing keys. `backup`, `restore` and `retain` operate on the review project only. An existing 0.12 guard adds step storage on its next valid decision; earlier permits stay spent, with no fabricated history. Without a processor pin it cannot take signed outcomes. Do not create a second live ledger for the same trust domain as an upgrade shortcut.

## Integration exercises 73–82

These are host-only tests, not additional frozen numerical reports. Run `python3 -B -m unittest discover -s tests -p test_lifecycle.py -v` with OpenSSH available. See [tests](../tests/authorization/test_lifecycle.py) and [projection controls](../tests/authorization/test_trust_history.py).

| Exercise | Check |
| --- | --- |
| 73 | Replay all four decisions after expiry without private keys. |
| 74 | Agent narrative is not an admissible witness or action field. |
| 75 | Reproduce the exact pre-correction prefix, including ties in receipt times. |
| 76 | Block non-permits, expiry and three of four concurrent simulation attempts. |
| 77 | Execute only the original action and refuse an observation for a changed amount. |
| 78 | Reject missing execution, wrong role/ID and out-of-order or different-effect outcomes. |
| 79 | Isolate policy revisions, reject unsupported contracts and prevent ordinary row deletion. |
| 80 | A negative correction changes the approval dependency and blocks a pending simulation. |
| 81 | Existing chain tracer defers on an untrusted delegation; an identity key cannot certify approval. This is a negative control, not a live multi-hop delegation service. |
| 82 | Replay all four graph versions after project backup/restore, retaining a review note without recreating execution rights. |
