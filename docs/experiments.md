# Controlled agent experiments

## Studio · start with one recording

Run `make try` with Docker Compose. Use the private URL and token in the terminal.
The release fixture uses local scripted responses, not a live provider. The model
matrix tests the experiment machinery, not whether a particular model is better.
**Neural Lab** remains an independent offline research view, not an activation
trace of a hosted model.

**API:** send one operation per authenticated POST to
`/api/projects/{id}/graphql`. The Studio schema viewer lists the complete types.

| Operation | Purpose |
| --- | --- |
| Query `differential(runId, branches, at, known)` | Compare a recorded root and up to 45 direct forks. Null if not bound. Use `changed { decision support path }`; null is not “unchanged”. |
| Mutation `localize(runId, candidates, at, known)` | Supply 1–4 distinct upstream span IDs and replacement `outputJson` strings. Studio tests one candidate at a time. Two orders, six forks per candidate at most. |
| Mutation `modelMatrix(runId, spanId, models, repeats, at, known)` | One exact model step; up to eight allowed alternatives and five rounds. Studio uses two rounds. A failed control invalidates every row. |
| Mutation `issueReceipt(runId, branches, at, known)` | Canonical support receipt plus detached SHA-256. Only complete runs. No prompts, agent code or full trace. IDs, decision labels and cutoffs are included. |
| Query `verifyReceipt(canonical, pin, at, known)` | Recompute against independently configured local evidence, not the agent's labels. No execution lookup required. |

Mutation access is restricted to owners and reviewers. Read access excludes upload-only
writers. Calls are synchronous; one controlled series per server. If a request times
out, inspect the executions before retrying. Individual runs persist; the grouped
table is session-local. Changing clocks recomputes support, **not** localization
or model trials. Export is a support calculation, not a certification of controls,
causation, provenance or safety.

### Bring a different instrumented agent

The operator owns the records and contract; they are **not** supplied by a
GraphQL caller. Set `VITRYC_EXPERIMENT_FILE` in the Studio process to a trusted
local JSON file with this shape:

```json
{"agent":"release-check","starter":"publish","positive":"promote","negative":"hold",
 "at":20,"known":30,"models":["fixture/hold","fixture/review"]}
```

Use a built-in starter name or a relative path to a trusted starter JSON with
one contract and a trace (see `src/engine/use_cases/publish.json`). In Docker,
mount the config and evidence read-only. Keep them separate from the editable
agent module. Bind the recording to that subject and contract using the metadata
below, register its matching zero-argument runner as in the [README](../README.md#reopen-a-local-agent),
and pass the model by keyword on a top-level leaf read. Use isolated test
credentials: unwrapped Python and provider calls may run. Keep the same question
and trust material on an offline verifier. No UI input selects an import or file
path on the server.

For the headless examples below use `make py CMD="-m examples.differential --known 21"`
or an optional native install. These examples use **ship** instead of Studio's
**promote**; both are positive labels for the same proposition.

## 8 · Did a different answer get better support?

```sh
python -m examples.differential --known 21
python -m examples.differential --known 25
python -m examples.differential --known 30
```

A coding assistant recommends shipping from a green test summary. A separate registry and CI
history tests a narrower claim: **does the published artifact match the reviewed artifact?**
At event time 20 the answer depends on when we ask:

| Knowledge through | Evidence | Original: ship | Control: ship | Edited summary: hold |
| --- | --- | --- | --- | --- |
| 21 | review missing | unknown | unknown | unknown |
| 25 | matching review | supported | supported | contradicted |
| 30 | registry correction | contradicted | contradicted | supported |

The intervention changes a retrieval result, not the independent records. The last run adds
a review-queue call. The no-op control checks reproducibility. Inspect `changed.decision`,
`changed.support` and `changed.path` independently: null means not comparable. The path is
ordered observed call structure (including parent, model, effect and status), not internal
reasoning. Replaying an otherwise identical successful call does not change that path.

For your own agent, construct a `vitryc.sdk.differential.Question` with the evidence run ID,
installed contract, two cutoffs and two exact decision strings. Bind it with
`trace(..., metadata={"question": question.binding()})`. Call
`compare(client, question, evidence, original, *direct_forks)` with stored RunRecords.
Only use a binary proposition for which negative means the selected contract is violated.
Unrecognized decisions, incomplete runs and simulations do not establish support. Recorded
agent labels are ignored. Binding is a caller assertion, not authentication. No action is
authorized by this comparison. For live agents, read [the replay limits](validation.md).

## 9 · What changes when the model request changes?

Run `python -m examples.model_matrix`. Two rounds compare the original summary reader,
a fixture that holds every release and one that abstains. A hold is supported **on this
case**, not evidence that always holding is a good policy. Abstention is unknown.

`vitryc.sdk.experiments.model_matrix` takes an explicit list of distinct alternate model
IDs, a trusted importable runner, an original run and the exact top-level model span ID.
Use a call that passes `model=` explicitly. Each fork starts from the same original.
The runner must route the keyword to the intended backend. A request label is not proof
of backend identity. We check the recorded arguments, context and replayed prefix.
An unchanged control runs first every round; drift stops the series. Treat excluded rows
as diagnostics only. A recorded runner error counts as an incomplete trial; a failed
control invalidates the series. Infrastructure failures without a saved run still
propagate. Do not score a partial series.

**Cost and privacy:** opt in only with approved inputs. Up to five rounds of one control
plus eight alternatives are permitted. Each fork can cause multiple billable calls and
stores a new full trace, not automatically redacted. Use a disposable store and
non-sensitive fixtures. No latency, price or quality ranking is inferred.

## 11 · Can another operator recompute the finding?

```sh
work=$(mktemp -d)
pin=$(python -m examples.portable_review "$work/demo")
cd "$work/demo"
python -m vitryc.sdk.receipt receipt.json --pin "$pin" --project project \
  --question question.json --evidence project/trace.json
```

The example creates both sides for practice; use an activated virtual environment.
In a real handoff keep the original digest independently, obtain the question,
evidence and trusted local contract separately, and transfer only the receipt.
The verifier requires the same contract and visible finding at the two cutoffs;
later corrections do not rewrite history. No trace DB, provider or runnable agent is needed.

`vitryc.sdk.receipt.issue` exports **support only**, not the execution path, model matrix
eligibility or causal conclusions. It excludes raw prompts, arguments, payloads and event
facts. Unrecognized decisions become null. Inspect IDs and decision labels before sharing:
they and the finding digest can still be sensitive. Canonical JSON is byte-exact, including
the trailing newline. The digest is not a signature. Replacing both bytes and pin can change
the asserted observations. A reviewer must establish their origin independently.
Exit 0 means the assessment reproduces, including unknown or contradicted results;
exit 2 means verification failed.

## 12 · Which upstream edits deserve investigation?

Run `python -m examples.localize`. The operator nominates two variables: an incorrect build
summary and a release channel. The summary edit changes the observed model request and
restores support twice; the channel edit changes context but leaves the decision unchanged.
Both start from the very same contradicted release. Inspect the controls before the edits.

`vitryc.sdk.localization.screen` accepts exact span IDs mapped to proposed JSON outputs.
Choose at most four top-level leaf reads (tool/retrieval) before a model call. It will not
invent a replacement or overwrite the final model response. Each candidate costs **up to
six forks**: fresh read, original-value substitution, new value, then reverse the order.
This is an explicit opt-in to potentially billable reads, not an automatic background job.
The same full-trace storage and replay limits as the model comparison apply.

| Result | Interpretation |
| --- | --- |
| abstained | No independently contradicted original to investigate. |
| lead | Repeated support restoration, changed downstream model request, stable controls. |
| decision_unchanged | This particular replacement did not change the decision. |
| inconclusive | Inspect the reason, e.g. drift, a blocked action, or missing model evidence. |

Use deterministic runners. The screen ignores per-call IDs, usage and timing in
recognized provider envelopes when comparing downstream model outputs. Because `usage`
is omitted from control comparisons, a silent token or reasoning-token spike that
preserves output text will not by itself trigger `unstable_control`. Tool-call IDs
remain untouched, so live providers that mint fresh `call_id` values on retry fail
closed as `unstable_control`. The screen retains the original spans and compares actual
model content, tool calls and unrecognized outputs strictly. Recorded runner errors make
the affected candidate inconclusive.
Repetition is on one case, not independent replication.
Hidden state, coincident changes and interactions are not ruled out. Multiple leads can
coexist; none proves necessity, a neural mechanism or a safe remediation.

### Review with a developer

Start from an unedited run. Before showing these examples, ask the developer to describe
the observed failure and propose one edit plus an irrelevant comparison. Record elapsed
time, failed attempts, incorrect diagnoses and whether they notice that early evidence
is incomplete. Repeat on a matched task with their usual tools, alternating tool order
across participants. Keep private traces local. Follow the [validation protocol](validation.md)
and report misses as well as successes. These fixtures are demonstrations, not that study.
