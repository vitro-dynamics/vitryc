# Persistent verification tasks · 0.24

Task state records what a claim was, what the host observed and which decision those observations support. It is **not** model memory, a worker queue with delivery guarantees or permission to act. The host owns the clock, source binding, evidence collection and any downstream actions. No connectors, timers, external service or model calls run on their own.

## Try it

Run `python -B -m examples.task_playback` from the checkout, or `python examples/task_playback.py` using the installed wheel. The [example](../examples/task_playback.py) creates a disposable project and reopens it before reading. The agent asserts that the review and publication both matched the approved artifact. The occurrence cutoff stays at 20 throughout.

| Known through | Change | Task state |
|---:|---|---|
| 20 | Agent claims clear | awaiting_evidence |
| 21 | Publication reported | awaiting_evidence |
| 25 | Review arrived, occurred at 10 | established |
| 30 | Registry corrected the earlier publication | refuted |
| 35 | Corrected record expired | awaiting_evidence, obtain publish |

Do not label the agent wrong at 25 because of a correction at 30. Do not resurrect the old publication at 35. Historical views remain available, including the exact task version before a revision. Evidence expiry changes the computed view on reads and writes, not through a background daemon. A source must issue a later observation to refresh the record.

```python
from vitryc import Vitryc
client = Vitryc('review')  # named project initialized with publish
pin = '84ef9ca724c76fe6d6439a7bc9f78a4ac8219b50c50fd22404d9cf8f183f539a'
task = client.tasks.create('release-42', contract='publish-v1', pin=pin, at=20, model='publisher')
task.claim('clear', actor='agent', known=20, expected_version=1, request='claim-1')
print(task.status(known=20))
print(client.tasks.pending(known=20))
```

For a new workflow review the policy and pin it independently. Use one task per claimant/attempt/contract/cut. Assertions are `clear` or `violation` of the selected policy; encode the proposition in that policy, not free text. A refuted negative assertion means the contract was clear. One assertion per task, up to 256 event versions, optional terminal `task.escalate(reason, known=..., expected_version=..., request=...)`. An escalation ends automated writes; keep the reason, use a new task for subsequent review. Multiple named agents relate through the contract dependency graph, not shared mutable model memory. Cross-task scheduling is the application's responsibility.

`task.observe(event, request='receipt-1', expected_version=2, expires=35, cost=1, exposure=0)` takes a normalized event like an element of `review/trace.json`. Only facts and observation time may change on corrections. Submit in nondecreasing knowledge order. `expires` is exclusive, in the same ticks as `seen`. Costs and exposure are operator-supplied nonnegative integer units per observation; not an API billing feed. To avoid double counting, allocate each shared cost once. Use opaque request IDs; retry an identical payload with the same ID to recover the original version, not an old clearance. A conflicting retry or stale new write raises `VersionConflict`. The transaction commits before acknowledgement. Read the latest status after a lost acknowledgement or duplicate. Keep inputs immutable during calls.

`client.tasks.get(id)` reopens a handle. `status`, `playback`, and `records` accept `known=` and an optional `version=` upper bound. `records` exposes raw, potentially sensitive payloads. Playback shows logical occurrence, knowledge, local record timestamp and version plus changed field names, not hidden model state. Equal knowledge ticks use submission order; use version to select an intermediate cut. A task is queryable once created even before its claim tick. Use current ticks to plan, not historical views to authorize. `pending(known=..., after=..., limit=50)` uses a scan cursor, not a lease; follow non-null `cursor` even on empty pages. Concurrent changes need a fresh scan.

CLI equivalents (all task commands are diagnostics, **not gate exit codes**):

```sh
vitryc --project review task create release-42 --contract publish-v1 --pin "$PIN" --model publisher --at 20
vitryc --project review task claim release-42 clear --actor agent --known 20 --request claim-1 --expected-version 1
vitryc --project review task observe release-42 publish-event.json --request receipt-1 --expected-version 2 --cost 1
vitryc --project review task playback release-42 --known 30
vitryc --project review task pending --known 30
```

## Evidence planning

`task.plan(known=21, offers=offers, objective='cost', budget=5)` or `task plan release-42 --known 21 --offers offers.json --budget 5`. Match `covers` exactly to the current `next` labels. Example for a missing review:

```json
[{"source":"ci-log","authority":"ci-owner","covers":["Obtain review"],"cost":2,"exposure":1,"permitted":true}]
```

For at most 12 offers the planner enumerates subsets covering all current requests, excludes denied options, requires distinct declared authority names across selected offers and applies an optional total cost ceiling. Optimize cost or exposure, then the other fee, then source count. No feasible cover or inconsistent bindings prompts escalation; only an explicit `escalate` writes it. For adaptive binary field strategies use `client.suggest`. Neither planner calls an API. A cover need not suffice after the contents arrive. Source names alone do not prove independence. Re-plan after each actual observation to stop early on a decisive contradiction. For at most ten visible records a decided task enumerates a smallest subset reproducing the current verdict. This is a diagnostic reduction, **not** a certificate that other records can be omitted, signature coverage, or a globally optimal acquisition order.

## Independent closure and spent challenges

Ordinary task observations are host-supplied, not authenticated by the task manager. For authenticated decisions use the [signed gate](Signed-sources.md). `signed-gate ... --consume Close close.json.sig` additionally requires a third, operator-selected principal distinct from every source signer. This authority must derive the terminal counts from independent records, check scope and prior heads, and sign the **entire operator request** in namespace `vitryc-close-v1`. Canonical bytes: `vitryc.authorization.once.canonical(request)` (sorted keys, ASCII JSON escapes, compact separators, no newline). The operator must provision separate keys and enforce their ownership. Never ask a witness to blindly countersign producer counts.

SDK: `client.consume_signed(request=request, sources=sources, allowed_signers=trust_path, max_age=60, witness='Close', witness_signature=signature_path)`. Verification precedes the write lock; freshness and previous consumed heads are checked at admission. Every valid result including violation or unknown consumes the challenge once in this working journal. Use `client.signed_record(run, version=1)` or `vitryc --project review signed-record RUN` to reconcile a lost response. Retrieval is historical, not permission to execute again. Preserve signed originals separately; journal checks validate consistency and pins, not signatures against a new trust file. Neither challenge generation nor action execution is performed by this command. Independent scope endorsement raises the bar but cannot repair a wrong or colluding witness. Separate copies, restoration of older cuts, lost databases and multiple hosts can each lose global spend history. Never authorize from a clone without independent reconciliation. Ordinary `signed_gate` remains stateless.

## Storage

New tables are additive on first write. Task events and witnessed check records are included in full backup/restore, logical checkpoints and extension checks. Use the current portable comparator. Do not apply the old history-only retention filter; it now refuses these journals. Protect local files and external pins. No automatic pruning, history rewrite, customer-data redaction or network access. Tasks store one entry per change, while legacy whole-trace ingestion still stores full versions.
