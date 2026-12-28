# Bring your own use case

An operator defines the question and the rules. An agent or host supplies observations. Vitryc evaluates those observations under the selected contract, without executing a plugin or treating the source as the author of its own rules.

## Start with a working example

Use the installed `vitryc` CLI below, or substitute `python3 -B run.py` in the source tree.

```sh
vitryc use-cases
vitryc init shipment --use-case cold-chain
vitryc --project shipment validate
vitryc --project shipment claim shipment/trace.json --contract cold-chain-v1 --at 20 --known 25
```

Keep the event cutoff `--at 20` fixed. Change `--known` to replay the evidence available to the operator:

| Known by | Evidence | Status |
| --- | --- | --- |
| 20 | Warehouse released the shipment; no inspection reading yet | `unknown` |
| 25 | The logger reported a peak of 7°C against an 8°C limit | `clear` |
| 30 | A correction raised the reported peak to 11°C | `violation` |

This checks the recorded evidence, not sensor calibration, source identity or physical safety. A release event alone does not establish that the temperature condition held.

## What stays local

`cold-chain` is a sample template, `cold-chain-v1` is the policy ID inside it, and `shipment-17` is one run. None is a hosted service. The wheel ships fictional templates. Your projects are separate. Keep real projects and draft JSON outside your checkout, e.g. under `$HOME/.local/share/vitryc/`.

`init` creates a local folder. `claim` and `gate` read it without saving. `ingest` explicitly writes the local journal. These commands do not sync, publish or push. As of 0.20.1 new, restored and retained projects ignore their entire contents in Git by default, as do backups. Existing directories are not modified. Git ignores do not protect already tracked files, forced adds, files outside the project, cloud-synced folders, CI logs or exported copies.

To intentionally extract **one policy** for review (not the sample events or journal):

```sh
vitryc --project shipment export-contract cold-chain-v1 > reviewed-rules.json
```

This writes JSON via shell redirection; it sends nothing. Review the file before sharing: definitions can include sensitive names, limits and business rules. The output is a single-entry registry for `policy-review`, not an `init` starter. In contrast, `use-cases --export` prints a bundled synthetic starter with its example trace. `claim` prints detailed evidence; prefer `gate` for a compact result when logging.

## Add a domain without modifying the package

```sh
vitryc use-cases --export cold-chain > my-case.json
# Edit my-case.json in your own repository. Then create a new directory:
vitryc init my-project --use-case ./my-case.json
vitryc --project my-project contracts
```

The file contains `contracts` (one named, versioned contract) and `trace` (a sample run). Pick a new ID, e.g. `chilled-v1`, and edit:

1. **Question:** `description` and `target`, the assertion to check.
2. **Rules:** `policies` with operator-supplied `known` constants and `rules`. A rule like `["Peak within limit", "le", "peak_c", "limit_c"]` compares a measured field with an operator constant. A trace cannot replace the constant. See [policy semantics](Policy-math.md).
3. **Evidence sources:** `requirements` maps each event ID to its agent, policy and prerequisites. Every requirement must be reachable from the target. Missing evidence is not a passing check.
4. **Example:** `trace` has `run`, `model` and `events`. Each event carries `id`, `agent`, `policy`, `at`, `seen`, `facts`, and any `requires` or `links`. Use an empty event list if evidence is not yet available. Corrections keep the same event identity and change the facts at a later `seen` tick.

Only use an operator-reviewed starter. `init` validates its structure before creating `contracts.json` and `trace.json` in a new project; it does not install global rules or write sample events to history. Use `ingest` to save explicitly. The original starter can be removed after initialization. Send only observations through the data path, not a new use-case definition for every run. Additional versioned contracts can live together in a project's existing `contracts.json`.

## Example: reject a stale report before model review

[Report contract](../examples/report-scope.json) · [Python integration](../examples/report_scope.py). From the checkout with Core installed:

```sh
vitryc init report-demo --use-case ./examples/report-scope.json
vitryc --project report-demo validate
vitryc --project report-demo claim report-demo/trace.json --contract report-scope-v1 --at 10 --known 12
python examples/report_scope.py
```

The sample requires revision 7 but receives 6. Its nine rules compare customer, account, document, revision, date and unit against the trusted request, and require that the report be current, consistent and complete. This two-field check needs no model training:

```json
["Revision matches", "eq", "revision", "requested_revision"]
```

The host takes `requested_revision` from the request and `revision` from the record. Never let a report populate both. The contract fixes `required_state` to `current` in `known`; only a new reviewed contract version can change that requirement. A flat list requires all checks. Use `all`, `any` or `if` for grouped alternatives and conditions; the supported operators are `eq`, `ne`, `lt`, `le`, `sum_le`, `in`, `subset`. For example, a numeric ceiling is a `le` rule whose right operand names a constant in `known`, not a literal embedded in the comparison. Use integers in a declared unit, not floats.

- Revision 6: `violation` → withhold the document.
- No reported revision: `unknown` → request evidence; do not guess.
- Revision 7 and all remaining checks satisfied: `clear` → review the content, **not** automatic approval of the proposed answer.

Malformed evidence is an input error, not a finding. Withhold on errors. The example uses synthetic timestamps and generates a pin locally. In production, load the operator-approved contract digest from a separate trusted configuration, bind the correct run and time cutoffs, and use `client.gate(...)["passed"]` to control routing. The host must authenticate both data sources, enforce tenant isolation and independently establish lifecycle and consistency. A field saying `consistent` is not a conflict detector. Code for domain-specific normalization lives in a reviewed adapter, not a user-submitted snippet. Keep old contract IDs and pins for replay.

### Compare two actual reports

`examples/report_scope.py` also defines `corroborate(client, request, registry, archive, run=..., pin=...)`. Supply the two report dictionaries from **separate trusted connectors**, each with the six scope fields, `lifecycle` and `content`. It derives agreement and completeness from those fields, ignoring any self-declared `sources`, `coverage` or `requested_...` values. One record cannot fill holes in the other. A disagreement withholds both texts, and `conflicts` names the disputed fields. A clear result returns the actual agreed text. Pass only that returned text onward. The starter uses synthetic times; update the evidence adapter for real observation cutoffs. A caller copying one record into both slots defeats the independence requirement. Exact text matching will withhold harmless differences, and identical errors can pass.

`examples/content_checks.py` shows how a trusted application can check certain eligible claims **without** a model. `check(domain, facts, claim)` returns `A` for supported and `B` for contradicted on its five deliberately narrow grammars. A `review` means the selected parser could not interpret the input: do not silently fall through to a different checker. `None` means there is no specialist for this domain. These examples do not make a free-form statement safe to execute or authorize a transaction.

### Check a transfer at a point in time

When the application has an authoritative event stream, use it rather than trying to infer transfers from prose. From the root of the extracted examples:

```python
from examples.custody import verify

result = verify(
    {"Lee": "K10", "Kai": "K11"}, [(1, "Lee", "Kai")],
    through=1, person="Kai", badge="K10", participants=["Lee", "Kai"],
)
assert result is True
```

`False` means the requested badge contradicts the ledger; `None` means withhold for invalid or insufficient evidence. Check `is True`, `is False` and `is None` separately. Supply a complete authenticated starting roster and strictly numbered swaps beginning at 1, not statements inferred by a model. `through=0` queries the starting state; later supplied swaps are validated but not applied. Verify completeness of the selected history and the cutoff separately: a well-formed but deliberately shortened ledger cannot attest to itself.

## Python SDK

```python
import json
from pathlib import Path
from vitryc import Vitryc

root = Path('warehouse-demo')
client = Vitryc.init(root, use_case='cold-chain')  # or Path('my-case.json')
trace = json.loads((root / 'trace.json').read_text())
for known in (20, 25, 30):
    result = client.verify(trace, contract='cold-chain-v1', at=20, known=known)
    print(known, result['status'])
```

For a native application payload, supply a trusted `EvidenceAdapter` that implements `normalize(payload)` and returns the minimal trace above. [SDK guide](Developer-quickstart.md). No module names are loaded from JSON.

## Scope

[Publishing](../vitryc/use_cases/publish.json), [cold-chain inspection](../vitryc/use_cases/cold-chain.json) and [payment review](../vitryc/use_cases/payment-review.json) use the same contract engine. The [legacy payment simulator](../vitryc/use_cases/payments/) retains a domain-specific receipt model and planner for historical experiments. Its `verify`, `analyze` and `plan` commands are not the general contract interface: use `claim` or `Vitryc.verify` for custom projects. A new starter does not create a new signed authorization scheme or portable record format. [record v1](../portable/README.md) remains limited to the A17 tracking claim.
