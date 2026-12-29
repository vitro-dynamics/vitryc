# Controlled agent experiments

Run the examples at the repository root after `python -m pip install -e .`.
They use authored fixtures, no credentials or network. They check the tool,
not whether people debug faster or a language model improved.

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
as diagnostics only. A provider exception propagates; do not score a partial series.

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
