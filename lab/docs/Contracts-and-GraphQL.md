# Vitryc by Vitro Dynamics Limited · GraphQL and evidence contracts

**Distribution:** GraphQL belongs to the optional **source lab**, not the Python wheel or isolated Core archive. Core users can call `Vitryc.verify`, `ingest`, `replay` and `compare` locally. There is no hosted Vitro Dynamics Limited endpoint. Use the SDL returned to the current caller, not a static client assumption. The two schema files are [queries](../vitryc/web/schema.graphql) and the opt-in [mutation](../vitryc/web/ingest.graphql).

Use fictional inputs only. One local process serves the dashboard, the existing JSON API and GraphQL. The verifier itself does not import a web framework, database driver, GraphQL or a model. The original payment engine is still an independent comparison implementation, not a second authority for unrelated policies.

## Five-minute walkthrough

```sh
docker compose up --build -d --wait
open http://127.0.0.1:8765/graphql
```

Or run `poetry sync && poetry run vitryc serve --read-only` from the project root. No second port, SaaS account or external scripts. Use `127.0.0.1`, not `localhost`. After the image or packages are installed the explorer works offline. Choose **Compare ticks**, then **Run** or ⌘/Ctrl+Enter. Try **Verify & plan**: set the reservation's `reserved` field to 5 (clear), then 2 (violation), then remove it (unknown). Remove the `reserve` relationship from `dispatch` while keeping the passing receipt. The finding must be **unknown**, not clear. Look under **Schema** for query arguments, defaults, input fields, enum values and nested result types. Search `missingLinks` or `executionStatus`. [Schema source](../vitryc/web/schema.graphql).

```sh
curl -sS http://127.0.0.1:8765/graphql -H 'Content-Type: application/json' \
  --data '{"query":"query Cut($k: Tick!) { demo(known: $k) { status evidenceState missing next } }","variables":{"k":43}}'
```

```json
{"data":{"demo":{"status":"unknown","evidenceState":"incomplete","missing":["review"],"next":["Obtain review"]}}}
```

The raw SDL is at `GET /schema.graphql`. Send a JSON object with `query`, optional `operationName` and `variables` to `POST /graphql`. The GraphQL engine uses standard introspection. GraphQL is **query-only by default**. A named local project started with `--allow-ingest` also exposes one [version-checked journal mutation](Developer-quickstart.md#ingest-and-explore). No subscriptions or remote reads. Browsing even an empty archive creates no database. Inspect `errors` as well as HTTP status: invalid documents return 400, resolver input errors can return HTTP 200 with `data: null` and `errors`. Invalid input is not a compliance finding. Local request limit 64 KiB; 4,096 tokens, 512 expanded selections and 32 selection levels. These limits are not a production authorization system. No public exposure or customer evidence.

| Query | Use |
| --- | --- |
| `contracts`, `verify` | Discover installed evidence requirements; check a trace against a separately selected root claim. |
| `suggest` | Rank possible next observations without fetching them. Return the decision basis or reason for stopping. |
| `demo` | Refund at two cutoffs. Try `at:41` and `known:43`, `50`, `70` → unknown, clear, violation. |
| `runs`, `snapshot`, `compare` | List explicitly saved versions, inspect a historical slice or compare knowledge times. A comparison is a list of changes, not a causal explanation. |
| `paymentCases`, `payment` | Inspect archived Qwen proposals and simulated payment outcomes. Test markers are not settlement. |
| `chainCases`, `traceChain` | Trace delegated authority from an effect to its root grant. Use [chain.json](../examples/chain.json) as the `document` variable. Missing or conflicting records are not denials. |
| `codingCases` | Compare GX-55 with controlled evidence variations. Inspect `timingBasis` and `executionStatus` separately from overall `status`. |

## Permissions, deployment and write example

Use `serve --read-only` for a demonstration. **A query-only GraphQL schema is not an HTTP-wide read-only mode.** Other endpoints such as `/save` can write unless the server or account prevents it. Never expose this lab on a public network. The direct server binds loopback; the Compose port must stay on loopback too. Use only on a trusted single-operator machine. Host and Origin checks are not authentication. Without `--accounts` the local caller is an operator. With accounts, HTTP Basic is confined to this local demo, not a production identity provider. No TLS is supplied. Treat the operational probes `/livez` and `/readyz` as visible to local users.

| Server and role | Queries and introspection | GraphQL ingest |
| --- | --- | --- |
| Read-only, viewer or reviewer | Available to authorized readers | Absent from SDL |
| Operator, default flags | Yes | Absent from SDL |
| Operator, named project with `--allow-ingest` | Yes | Explicit save only |

Start a disposable synthetic project from the full lab directory. Stop any existing server on the same port first.

```sh
poetry run vitryc init review
poetry run vitryc --project review serve --allow-ingest
```

In the explorer, set variables to `{"trace": <the object in review/trace.json>, "version": 0}`. Paste the object itself, not a filename or JSON-encoded string. Execute:

```graphql
mutation Save($trace: TraceInput!, $version: Int!) {
  ingest(contract: "publish-v1", trace: $trace, expectedVersion: $version) {
    run version created
  }
}
```

First save: `release-42`, version 1, created true. Send the **full history**, never only a delta. A stale version returns `errors[].extensions.code = VERSION_CONFLICT`; query `runs` and reconcile before retrying. The identical normalized trace at the current version returns created false. Each ingest is a separate save, not a transaction over a multi-field operation. Review without repeating the write:

```graphql
query Review {
  runs { run version savedUtc }
  snapshot(run: "release-42", version: 1, target: "publish", at: 20, known: 30) {
    status evidenceState failed
  }
  compare(run: "release-42", version: 1, target: "publish", at: 20, before: 25, after: 30) {
    before after revised
  }
}
```

Expect a change from `clear` to `violation` with `publish` revised. Unsupported inputs produce `INVALID_INPUT`; storage failures produce `STORAGE_ERROR`. Parse/validation errors need not carry a code. Reject results with errors, missing data or an unexpected contract. An `unknown` finding is valid but unresolved. Only use the API for its listed operations: task scorecards, model diagnostics and signed checks remain SDK/CLI workflows. Do not include private traces in URLs, issue reports, CI output or shared browser sessions.

## Authority chains

Choose **Authority chains** to compare all ten examples. To supply your own fictional chain, paste the query below and set the variables to `{"document": <contents of examples/chain.json>}`. The record kinds have distinct required fields; see `ChainRecord` in the explorer. The API reuses the CLI and JSON tracer, including source filtering and duplicate handling.

```graphql
query Trace($document: ChainInput!) {
  traceChain(document: $document) {
    status missing conflict violations ignored
    path { id kind parent issuer subject actor at until }
  }
}
```

The intact example returns `G1 → D1 → D2 → A1 → E1`. Delete D1 and the result is `unknown` with `missing: "D1"`. The remaining path is partial, not evidence that a root authorized it.

## One contract, three interfaces

```sh
# CLI: no persistence unless you explicitly save.
docker compose run --rm lab contracts
docker compose run --rm lab claim examples/dispatch.json --contract dispatch-v1 --at 2 --known 3
docker compose run --rm lab claim examples/dispatch.json --contract dispatch-v1 --at 2 --known 4
# --graph exports the entire versioned input, NOT a time-filtered disclosure.
docker compose run --rm -T lab claim examples/dispatch.json --contract dispatch-v1 --graph | docker compose run --rm -T lab save -
```

After saving, query the version returned by `save`:

```graphql
query History {
  snapshot(run:"shipment-7", version:1, target:"dispatch", at:2, known:3) {
    contract status evidenceState pending next
    events { id agent at seen facts }
  }
  compare(run:"shipment-7", version:1, target:"dispatch", at:2, before:3, after:4) {
    before after revised
  }
}
```

Expect `Read reserve.reserved` at +3 and `unknown → clear`, revised `reserve`, at +4. The `dispatch` event didn't change. The investigator learned something about an earlier reservation. The original record remains visible at the old knowledge time.

To integrate from another language, put the contents of [dispatch.json](../examples/dispatch.json) into the `$trace` variable. `Tick` accepts nonnegative integers up to the browser-safe limit. `Facts` is a policy-specific object, not a query language. Use `contracts { requirements { fields } }` to discover field names. The workbench accepts only policy-supported types. Use the same time unit throughout one run.

```graphql
query Check($trace: TraceInput!) {
  verify(contract:"dispatch-v1", trace:$trace, at:2, known:3) {
    target status evidenceState missing missingLinks conflicts pending failed next
  }
}
```

For plain HTTP, `GET /contracts` lists installed requirements. `POST /claim` takes `{"contract":"dispatch-v1","doc":<dispatch.json object>,"at":2,"known":3}`. Python calls `Vitryc().verify(doc, contract="dispatch-v1", at=2, known=3)` after `from vitryc import Vitryc`. JSON/CLI use snake_case and GraphQL uses camelCase. The older payment-only `POST /verify` is unchanged.

## What is actually established

1. **Bind.** A trusted caller chooses `refund-v1`, `dispatch-v1`, `ci-v1` or an operator-installed project contract outside the trace. [contracts.json](../vitryc/rules/contracts.json) pins a root, node IDs, actor labels, policies, constants and mandatory direct edges. The application must decide which contract applies; a GraphQL client choosing a different contract is asking a different question. The minimal input is `run`, `model`, `events`. Legacy graphs can also be bound locally if their policies match. A bound bundle pins the full topology, root and policies. New requirements need a new ID; never edit the meaning of an archived version. Keep historic versions installed. Loading an unsupported or mismatched specification fails, rather than silently reinterpreting old evidence.
2. **Project.** [history.py](../vitryc/journal/history.py) selects the latest version with occurrence and knowledge times within the requested cuts. For a contract, mandatory ancestors come from the installed requirements; observed edges are checked against those requirements. Context links do not count. Missing records, missing bindings and missing field values are distinct. An orphan failure cannot prove a violation. A linked known breach can decide the claim despite unrelated gaps. Conflicting bindings yield `unknown` with `inconsistent`; malformed evidence is rejected separately. Only facts can be revised in the same run. Repairing an existing structural link requires a new run, not an overwrite.
3. **Explain.** `status` answers the claim; `evidenceState` describes coverage (`complete`, `incomplete`, `inconsistent` or legacy `declared_only`). `next` on a finding lists outstanding requests, not a cost ranking. Historical `dag-v1` runs only certify the declared graph; they have not been retroactively upgraded. For completeness-sensitive checks use `verify`/`claim`, not an arbitrary graph target. The history dashboard defaults to the bound refund demo, with a separate run ID from the old demo.
4. **Plan.** [investigation.py](../vitryc/rules/investigation.py) first requires resolvable bindings and records, then uses only active policy inputs. Unavailable inactive branches no longer block the selected branch. `suggest` never performs a lookup. The model supports up to five independent binary choices. Fees are additive; outcomes are equally weighted for planning. No probability calibration or guarantee outside those choices.
5. **Store.** The CLI, dashboard and GraphQL read [one versioned journal](../vitryc/journal/archive.py), only written by explicit saves. The original FastAPI PoC database is not converted or queried by this service. Preserve it as historical evidence. Existing Lab journals require no schema change. Run IDs are local, version numbers identify bundle saves, and `seen` is the investigator's logical clock, not a trusted arrival timestamp.

## Exact mode is conditional, not new evidence

```sh
docker compose run --rm lab strategy examples/closed-model.json
docker compose run --rm lab strategy examples/closed-model.json --exact
docker compose run --rm lab suggest examples/graph-plan.json --exact
```

In the first example the same revision is compared for equality and inequality. The default planner keeps its original observation-only semantics and needs a read. The standalone [correlation-aware evaluator](Policy-math.md) can now resolve this particular tautology without a read; it does not alter the planner or the stored snapshot. With a closed domain `{0,1}`, every admissible completion satisfies the disjunction, so exact mode returns `clear`, `basis: model`, `observed_status: unknown` and zero reads. Denied sources remain possible worlds but cannot be read. `exact` does not rewrite facts or upgrade the historical snapshot. A domain learned from a sample is **not** necessarily exhaustive. Do not enable exact mode unless the application can defend the domain and its independence assumptions.

## Boundaries before a pilot

GX-55's Git metadata check remains clear; the actual execution time was not independently witnessed. See [coding timing](Coding-timing.md). Agent names, source identities and timestamps here are supplied assertions; a self-consistent fabrication can still pass. Evidence contracts describe expected records, not cryptographic provenance, independent custody or production coverage. Use reviewer-controlled adapters and separately authenticated policy selection before external deployment. Neither this release nor historical model measurements demonstrate human savings, legal responsibility or commercial novelty.
