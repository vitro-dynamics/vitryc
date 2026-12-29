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
