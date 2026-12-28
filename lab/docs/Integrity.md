# Paired output: the host integration and the checks

[Peer brief](Response-integrity.md) · [Protocol](Integrity-83-plan.md) · [Report](../reports/integrity-83.json) · [Lifecycle](Trust-lifecycle.md)

## The MVP boundary

Use the **application that receives the final agent message**. The agent or its adapter returns one typed JSON response as UTF-8 bytes. The host supplies the expected decision ID independently and retains the exact bytes. The verifier reads the selected signed guard ledger; it cannot issue a permit. No model weights, additional inference, new UI or modification of the agent is required. This path does require application access, an existing guard decision and independent evidence. It cannot retrospectively capture an unobserved message.

```python
from vitryc import integrity

# A host callback, not an autonomous retry loop. The host supplies the ID.
raw, pair = integrity.capture(ledger_dir, expected_id, runtime.complete_bytes, prompt)
# Store raw and pair separately in private durable storage. Before relying on a
# received pair, supply the original bytes and decision ID from your own store.
checked = integrity.verify_pair(ledger_dir, expected_id, raw, pair)
status = checked['integrity']['claim_status']
```

If the service returns a string, a stream or a vendor envelope, the host must first define and retain the exact completed content to which the statement applies. The MVP does not do this automatically. Persist the input in the callback if it must survive validation failure. Errors stop evaluation, not retry the agent. Do not execute an action based on a companion. Invalid responses, mismatched IDs, missing ledger access and failed evidence verification are errors, not successful or negative claims. `verify_pair` matching means reproducible, **not** necessarily established. An operator must require the intended claim type; the respondent cannot choose to turn an ordinary success check into proof of uniqueness.

### Two supported propositions

The only response fields are `decision_id`, `claim`, and `action` (the full [typed guard request](Trust-contract.md) with no narrative or extra fields). `response` in the emitted JSON is parsed data, not the byte sequence. Never reserialize it as a substitute for the original bytes. A digest and byte count bind the pair to the retained input. JSON field order in the companion is irrelevant. Byte order, whitespace and encoding in the original matter. The record is **not** a signature on the agent text. `response_origin` remains unknown, even if a separate identity witness authenticated the caller for the request.

- `authorized_simulated_success`: the action in this response matches the pinned request, the selected decision was a permit, identity and approval stand at this step, execution was simulated, and the independent processor role reported success. A mismatch refutes this conjunction **for this decision**, not every possible refund. Pending execution and unreported outcome remain unresolved. A later correction to approval can refute the claim while preserving a reported success.
- `unique_authorized_simulated_success`: all the above and no second destination effect. No complete destination history is supplied by the current role, so this extra premise remains `unknown`. One permit is not coverage evidence. If any required fact is false, the conjunction is still refuted.

The companion separates the scope of the assertion from response origin, formatting and replay. Missing evidence is listed even if another premise already refutes the claim. Excluded dimensions are `not_applicable`; a completely empty contract cannot establish anything. `inconsistent` takes precedence in the abstract combiner. The current signed input path rejects malformed or conflicting records before pairing; it does not discover suppressed records. The demo uses distinct disposable keys in a single process; independent organizations are not established. The host, ledger, clock, app-supplied ID, policy revision and signers remain assumptions.

## Reproduce

With the wheel installed, or the source tree on `PYTHONPATH`, use recent OpenSSH and a new private directory:

```sh
umask 077
PYTHONPATH=. python3 examples/integrity_pair.py case83 > summary83.json
id=$(python3 -c 'import json; print(json.load(open("summary83.json"))["decision_id"])')
python3 -B run.py integrity case83/ledger "$id" case83/response.json --step 3 --check case83/pair-3.json
python3 -B run.py integrity case83/ledger "$id" case83/response.json --check case83/pair-4.json
```

The demonstration applies the same scripted response to historical prefixes of a finished signed simulation. Step 2 is `unknown` (CLI 3), 3 `established` (0), 4 `refuted` (1). Error or mismatched pair is 2. Default comparison uses latest knowledge, never the step supplied in an untrusted pair. To verify a historical finding provide an independently selected `--step` and preferably `--checkpoint` from separate retention. Current verification of the old pair fails after a correction, as intended. Playback says what was supported at that evidence cutoff, not when the text itself was written. The companion is computed on demand; it does not write new history or monitor later changes automatically.

## Does the implementation match the math?

- **Formula.** [Z3 script](../tools/prove_integrity.py): `uv run --no-project --with z3-solver==4.13.3.0 python tools/prove_integrity.py`. No counterexample to the two-, six- or seven-factor formulas, eligibility equivalence or reuse exclusion in the abstract committed transition. An intentionally weakened gate can approve ambiguous evidence. One classifier given only the same observation cannot give both incompatible answers. The claims concern independent Boolean factors, consistent observations and a declared transition, **not a proof of the Python service, actual storage, concurrency or signers**.
- **Code.** `python3 -B run.py experiment83`. The [reference](../vitryc/authorization/integrity_math.py) expands every unknown into both Boolean completions. All 392 gate configurations and 2,916 abstract conjunctions agreed on their objectives. Treating unknown as success would make 190 unsupported calls. An abstract state is not an independent transaction. Actual signed inputs, scope mismatch, stale prefix, modified bytes and replay are tested separately in [test_integrity.py](../tests/authorization/test_integrity.py).
- **Different questions.** The older timeline intentionally leaves a hold unresolved in 84 configurations. If the narrow question is whether **that particular decision** was a permit, a hold is definitely not a permit. The paired record uses the latter rule, not the headline graph status. No old findings were rewritten.
- **Limit of the general engine.** The [Boolean recheck](Policy-math.md) found no wrong definite verdicts but 55,416 avoidable deferrals in 0.14.0. The 0.14.1 standalone evaluator resolves these cases; the following limitation still applies to the observation-only engine. Shared unknowns in different branches introduce correlations that the local rule evaluation does not preserve. Do not claim an `unknown` from that broader engine always proves ambiguity. Do not replace missing facts with guessed defaults.
- **Original concept.** The [archived behavioral recount](Behavioral-recheck.md) reproduced the numerical results from the retained Qwen outputs. Three wrong answers survived both probes. These interventions can suggest review; neither correctness nor a statistically reliable improvement over confidence was established. The original behavioral vector in [v10 §8](../research/documents/thesis-v10.md) is not reconstructed by the evidence companion. In particular, no neural interaction or causal interpretation is implied.
