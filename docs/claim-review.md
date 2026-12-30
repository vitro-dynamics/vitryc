# Check one agent answer against an independent record

**Question:** can we fill an order for ten units? **Agent:** enough. **Warehouse:** eight. The record can be genuine, current and for the right item while the agent's answer is wrong. `review-claim` checks both questions. It never changes the source or substitutes a new agent output.

## Run and recheck

From the checkout with the SDK installed, use only the fictional fixtures below for this demo. The command intentionally exits **1**, both initially and on successful recheck, because the claim is contradicted.

```sh
work=$(mktemp -d)
q=examples/evidence/stock-question.json
s=examples/evidence/stock-snapshot.json
vitryc review-claim "$q" "$s" --trusted-local > "$work/review.json" || test "$?" = 1
vitryc review-claim "$q" "$s" --trusted-local --check "$work/review.json" || test "$?" = 1
```

| Exit | Reason | What the caller has learned |
| --- | --- | --- |
| 0 | `supported` | The proposed positive **or negative** label matches the independent comparison. |
| 1 | `contradicted` | An eligible fact supports the other label. Preserve the original; investigate the discrepancy. |
| 3 | `abstained` | Evidence resolves the question; the agent did not answer. |
| 3 | `missing_field`, `unavailable`, `not_seen`, `not_yet_valid`, `stale`, `revoked`, `wrong_source`, `wrong_subject`, `wrong_revision` | No usable fact for this question. Don't turn missing information into a negative answer. |
| 2 | Input, signature or receipt error | Stop; do not use the output as a decision. |

Only `supported` passes the proposed label through as `verdict`. For every other finding `verdict` is `unknown`. `reference` is the independent answer when one exists. **Exit 0 is not permission to act:** a correctly proposed denial is also supported.

## Integrate in Python

```python
from pathlib import Path
import json
from vitryc.sdk.claims import review_claim

# The host owns the question and label mapping. Only the proposal comes from the agent.
question = json.loads(Path('examples/evidence/stock-question.json').read_bytes())
snapshot = json.loads(Path('examples/evidence/stock-snapshot.json').read_bytes())
review = review_claim(question, snapshot)
assert (review['binding'], review['proposal']) == ('eligible', 'enough')
assert (review['reference'], review['reason']) == ('short', 'contradicted')
assert review['verdict'] == 'unknown'

saved = json.dumps(review).encode()
review_claim(question, snapshot, check=saved)  # raises ValueError if it differs
```

Use `claim op fields[field]`, in that order. Choose `eq`/`ne` for same-type identifiers or nonnegative integers, `le`/`lt` for integers, `sum_le` for an integer list and a limit, `in` for an identifier in an identifier list, or `subset` for two identifier lists. Keep codes with leading zeroes as strings. Use two distinct labels plus the reserved `unknown`. These are closed, typed comparisons, not free-text entailment. For multiple facts, use `evaluate` or a pinned `gate` contract instead.

The host must select the source, subject, immutable revision, scope, cutoffs and question independently of the agent. Read the record and metadata together, from that source. `at` selects an event in `[valid_from, valid_until)`; `known` selects the exact knowledge snapshot. `seen` is the first observation time. `revocation` is `[effective, first_known]`, or `null` for an authoritative report of no revocation. Pass `record: null` and `fields: {}` when status is unavailable. Do not describe incomplete source coverage as unrevoked.

## Verify the source as well

For signed snapshots, use an independently provisioned OpenSSH allowed-signers file. The expected source ID is the signer principal. The source signs the exact snapshot bytes in namespace `vitryc-record-v1`. Do **not** let the agent supply the trust file, private key, expected identity or evidence. A source operator could run:

```sh
ssh-keygen -Y sign -f "$WAREHOUSE_SIGNING_KEY" -n vitryc-record-v1 "$s"
```

The verifier needs no private key:

```sh
vitryc review-claim "$q" "$s" --signature "$s.sig" --allowed-signers "$TRUSTED_SIGNERS"
```

In Python, use `review_signed(question, raw_bytes, signature=signature_path, allowed_signers=trust_path, check=saved_signed_receipt)` from `vitryc.sdk.claims`. Omit `check` to issue a new receipt. Verification never falls back to local trust. A source signature authenticates its statement, not the source's honesty, completeness, or current freshness. Historical replay does not grant live clearance. For multiple issuers, independent watermarks and a fresh challenge, see `vitryc signed-gate --help`.

## Require two signed sources

If an upstream record can be wrong, require a second, separately collected
observation. The host picks both source principals, not the agent or the files.
Use the same subject, immutable revision, field, units, event time and knowledge
cutoff. Each source signs its own snapshot with its own `record.ref.source`.
Provision both principals in the operator's allowed-signers file with distinct
plain Ed25519 keys. This stricter mode requires OpenSSH to report the verified
SHA-256 key fingerprint; it fails closed if key identity is unavailable.

```sh
vitryc review-claim "$q" "$s" --signature "$s.sig" --allowed-signers "$TRUSTED_SIGNERS" \
  --witness-source inventory-counter --witness "$w" --witness-signature "$w.sig"
```

- `matched`: both records are eligible and the selected field values match
  exactly (including array order). Now compare the proposal with that value.
  Both sources may agree that the proposal is wrong.
- `evidence_conflict`: values differ, even if both would clear the same
  threshold. `evidence_incomplete`: at least one record or field is unusable.
  Both return exit 3 with unknown reference and verdict.
- Invalid signatures, missing required files, reused signer keys or a changed
  saved receipt are errors (exit 2). There is no single-source fallback.
  Use the same inputs with `--check` to recompute the two-source receipt.

The combined `binding` is eligible only if both records are eligible; the
receipt includes `primary_binding` and `witness_binding`. Eligibility alone
does not imply agreement, support or permission.

The SDK equivalent is `vitryc.sdk.claims.review_corroborated`. In Studio set
`VITRYC_REVIEW_WITNESS` to the second principal alongside `VITRYC_REVIEW_SIGNERS`
and `VITRYC_REVIEW_DIR`. Include `witness.json`, `witness.json.sig` and the
two-source `review.json` per run. Signed review and trusted-local prevention
panels are separate modes.

**What this does not establish:** two keys can be controlled by one person.
Two systems can copy the same false input. Independent collection and the
authority of each source remain operator responsibilities. This is not a vote,
a live freshness guarantee or authorization to act.

## Receipt scope

A receipt includes labels, cutoffs, reasons, verification mode and digests of the parsed question and snapshot. It excludes the raw field values. Digests can still reveal guesses about low-entropy data. Retain original inputs and evidence of the observed proposal separately. `--check` recomputes the whole receipt from supplied inputs; it does not prove who ran the agent or authenticate an entirely replaced set of inputs.
