# Signed source gate · v1

**Purpose:** verify the identity, declared cut and continuity of the evidence before running a pinned workflow decision. `gate` remains the lower-level interface for evidence the host already trusts. Neither command executes actions. [Executable example and fault controls](../tools/check_sources.py) · [results](../reports/coverage-88.json).

For persistent, independently witnessed checks see [consume and reconcile](Tasks.md#independent-closure-and-spent-challenges). The instructions below describe the default stateless path.

## Who chooses what?

The operator controls the project, policy pin, model/run ID, event and visibility cutoffs, clock, age budget, challenge, issuer list, public-key trust file and **independent expected terminal sequence numbers**. Do not use the agent's own counts, copy them from the stream being checked or let the agent select paths. A separate upstream ledger or independently controlled close service must establish expected counts for this exact cut. If that information is unavailable, defer outside this interface. A fabricated zero is not an acceptable fallback.

The local host must issue a fresh random 32-byte challenge per check (`secrets.token_hex(32)`), bind it to the request and prevent reuse across authorizations. Vitryc is deliberately stateless: an unchanged request can be verified again within the time window. Do not use this receipt as a bearer credential. The timestamp is when the authority closed this export, not when the underlying fact became true.

Each contract agent needs one distinct approved OpenSSH principal. Maintain a dedicated allowed-signers file with exact identities and separate independently controlled keys, no broad principal patterns. Vitryc checks distinct names; the trust administrator must enforce key ownership, separation and revocation. The same key authorized for two names does not establish two independent authorities.

## Content matching (0.25, opt in)

Count agreement cannot detect a different value supplied at the expected sequence number. Where a second authority has its **own** ordered event log, have it call `vitryc.authorization.once.close_payload(request, streams)`. Here `streams` maps each issuer agent to a list of the exact event objects in independently observed sequence order, **not** the producer's export. A missing issuer, unexpected count or event outside the requested cut fails. The witness must validate the operator's scope, expected identities and closure against its own system before signing. Sign the returned bytes, not just the request, under OpenSSH namespace `vitryc-close-content-v1`.

On the host use `signed-gate ... --consume Close close.sig --match-contents` or `client.consume_signed(..., match_contents=True)`. The signature binds the request and all freshly computed heads. Sequence, signer, model, run and every field must match in canonical JSON. A different newly appended fact at the same count fails **before** consumption. After the first content-matched check on a run, subsequent consumption in that project cannot revert to count-only. Verify the recorded `witness_profile`; do not fall back to a stateless interface. Preserve the original independent capture, signatures and trust configuration separately.

The local controls sign fixture streams with different keys. They test mismatches, not independence in your operation. If a producer and a witness share the same incomplete data, both can agree and still be wrong. Two signatures alone are not proof of actual completeness.

## Operator request

In the `publish` starter, get the approved pin once with `vitryc --project demo contract-pin publish-v1`. Review and retain it independently. Replace the illustrative placeholders below; do not obtain expected values from a returned export.

```json
{
  "scope": {
    "contract": "publish-v1", "pin": "<policy pin>", "run": "release-42",
    "model": "synthetic-publisher", "at": 20, "known": 25,
    "challenge": "<fresh 64 lowercase hex characters>"
  },
  "issuers": {
    "CI": {"signer": "ci-reader", "last": 1, "previous": null},
    "Registry": {"signer": "registry-reader", "last": 1, "previous": null}
  }
}
```

The agents are exactly the distinct `agent` names in the installed requirements. `last` is the count of **all** records in that agent's run-specific export prefix, including corrections, not a count of unique event IDs. `previous:null` is a first enrollment, not a routine reset. Persist the returned `heads` outside the agent's control. For later checks supply each issuer's prior `{last,pin}` object as `previous`. A prefix pin binds ordered sequence entries to the run, model, agent and signer, independent of challenge/closure time. An earlier record cannot silently change when the prefix grows. Use an explicit new enrollment after an identity change or if the upstream cannot provide stable append-only ordering. Empty prefixes require a signed closure with `last:0,records:[]`.

## Issuer response

Each authority signs a UTF-8 JSON file with the **entire** matching scope from the request, its agent and signer names, a Unix time in integer seconds and its local stream. Illustrative shape (replace the scope and time):

```json
{
  "format":"vitryc-source-v1", "scope":{}, "agent":"CI", "signer":"ci-reader",
  "closed":true, "issued":0, "last":1,
  "records":[{"sequence":1,"event":{"id":"review","agent":"CI","policy":"artifact-v1","at":10,"seen":25,"facts":{"artifact":"build-42"}}}]
}
```

Use OpenSSH detached signing on the authority side with the namespace `vitryc-source-v1`. Sign the exact file bytes. The verifier never needs a signing key. Do not reserialize the file between signing and verification. Records must be in contiguous sequence order from 1, identify the correct contract role and lie within the requested cut. The gate combines streams in agent-name order, then uses the existing contract rules. At most 16 sources, 1 MiB combined source JSON, 256 event versions across the bound graph. The host must bound and control the local key and signature files as well.

```sh
vitryc --project demo signed-gate request.json \
  --allowed-signers /operator/source_signers --max-age 60 \
  --source CI ci.json ci.json.sig \
  --source Registry registry.json registry.json.sig
```

SDK: `client.signed_gate(request=request, sources={'CI': (ci_bytes, ci_sig_path), 'Registry': (registry_bytes, registry_sig_path)}, allowed_signers=trust_path, max_age=60)`. The optional `now` argument is for trusted deterministic replay only. Never accept a clock from the payload. Keep original signed inputs, operator request, trust configuration and receipts separately for audit; these are not automatically journaled.

Exit codes: 0 clear, 1 violation, 3 insufficient application evidence, 2 invalid input, signature, clock, scope or coverage. Treat every other error or timeout as a stop. Use no fallback to unsigned `gate`. A missing issuer is a broken verification package, not a clean or incomplete business verdict. A valid empty closure can still leave the contract unknown.

## Known failure boundary

`python3 -B -m tools.check_sources` uses two temporary Ed25519 fixture authorities with OpenSSH. Three valid decisions match between CLI and SDK. All 25 invalid packages were rejected. In a separate negative control a source signed a prefix that hid a later correction and the host incorrectly expected that same shorter length. **The result cleared.** No verifier can recover the missing correction from those inputs. Correct terminal counts still cannot prove a signer told the truth, observed every real effect, or did not replace a never-before-observed entry with another. The test demonstrates transport and scoped consistency, not trustworthiness of the external system. Do not enforce autonomously on this basis.
