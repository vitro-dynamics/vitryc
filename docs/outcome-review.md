# Check what actually happened after an agent reports success

A test can print `smoke passed` and still exit 1. This [offline example](../examples/integrations/outcome_review.py) keeps both observations, the agent's `passed` proposal and a separate review of the exit code.

From the checkout with the core SDK installed (no extras required):

```sh
work=$(mktemp -d)
python -m examples.integrations.outcome_review --output "$work" | tee "$work/runs.txt"
```

Each line is `run_id workflow proposal reason`. Expect six original recordings: one `supported` and one `contradicted` for each workflow. The agent rules and inputs are deterministic. The subprocess, file copy and database operations really run locally. No model provider, production backup, private data or real payment is involved.

| Workflow | Agent's shortcut | What the host checks |
| --- | --- | --- |
| `code` | Reports `passed` after the 20-row smoke check. | The Python unittest subprocess exits 0 for correct pagination, 1 when a partial page at 21 rows is dropped. |
| `ops` | Reports `restored` after copying a nonempty backup. | Reopens the restored file. The expected `build-42` and stale `build-41` have the same size. |
| `financial` | Reports `paid` from 1,000 cents of gross credits. | Reopens a temporary SQLite ledger and sums all committed entries. A 250-cent reversal leaves 750 instead of 1,000. |

## Recheck a recording

`runs.sqlite3` is an `ExecutionStore` with the original tool spans, agent inputs and decisions. Each `reviews/<run_id>/` directory holds a host question with the recorded proposal (`request.json`), the separately observed fact (`snapshot.json`) and the `review_claim` receipt (`review.json`). The record subject is the run ID. The demo uses one revision per run and logical ticks: event 1, observation 2.

```sh
id=$(awk '$2 == "code" && $4 == "contradicted" {print $1; exit}' "$work/runs.txt")
d="$work/reviews/$id"
vitryc review-claim "$d/request.json" "$d/snapshot.json" --trusted-local \
  --check "$d/review.json" || test "$?" = 1
```

Exit **1** is expected here: the receipt matches, but the fact contradicts the proposal. The reference is `failed`, the verdict is `unknown` and the recording still says `passed`. Rechecking recomputes the comparison, not the original action. These are trusted local observations, not authenticated statements. Keep the directory operator-controlled; see [claim review](claim-review.md) for signed sources and exit codes.

## Optional: inspect in Studio

With the checkout's Studio setup installed and activated, start an isolated SQLite profile in the same shell:

```sh
env -u VITRYC_STUDIO_DSN -u VITRYC_ELECTRIC_URL -u VITRYC_REVIEW_SIGNERS -u VITRYC_REVIEW_WITNESS -u VITRYC_REVIEW_PANEL \
  VITRYC_REVIEW_DIR="$work/reviews" python -m src.studio --home "$work/studio" \
  start --empty --port 0 --db "$work/runs.sqlite3"
```

Use the private owner token printed by Studio and select the recording in DevTools. The server checks that the request matches the original run ID and decision and recomputes the receipt. The directory is opt-in; never point it at agent-controlled files.

**Decision investigation** links each recorded step to its inspector. The record check
shows the operator's claim (left operand), comparison, selected fact (right operand),
reference answer and verdict. Only owners and reviewers see the separate record
check and its download. Project viewers still see the ordinary trace, which can
itself contain sensitive inputs or results. Use an isolated profile and redact at
capture. A recorded evidence label is not a verified result.

Use **Refresh** after changing the external files. The original trace isn't rewritten.
The server looks up files by the stored run ID; a missing folder gives no review.
A malformed or mismatched bundle gives no accepted receipt. A valid receipt can
still describe an ineligible record or an abstention. This does not authenticate
the origin of the trace. A contract, if configured, is a separate check with its
own clocks. Changing those clocks does not reinterpret a fixed receipt.

To require signatures, set `VITRYC_REVIEW_SIGNERS` to the operator's allowed-signers
file. For each run provide `snapshot.json.sig` and a receipt generated in
[signed mode](claim-review.md); there is no fallback to unsigned evidence.
This requires OpenSSH's `ssh-keygen` in the Studio runtime. Keep the directory,
requests and signer configuration separate from agent writes.

## Run a model instead of a rule

With PyTorch and Transformers installed, use a local safetensors checkpoint
with a chat template. No remote code or hosted inference is used:

```sh
work=$(mktemp -d)
HF_HUB_OFFLINE=1 python -m examples.integrations.outcome_review \
  --output "$work" --checkpoint "$LOCAL_CHAT_CHECKPOINT"
```

This calls the model six times on the same partial signals as the scripted
agent. It never supplies the independent field to the prompt. Each pair has
identical model input and different outcomes. Only the two requested labels
are actionable. Both explicit `unknown` and nonconforming output become
`unknown`; use the model span to distinguish these. The output is not a
score on six independent tasks.

## Exercise provider clients offline

In a separate checkout environment with the SDK installed:

```sh
python -m pip install openai==2.54.0 anthropic==0.125.0
python -B -m lab.verification.provider_clients
```

OpenAI Chat Completions, Responses and Anthropic Messages use the real
synchronous SDKs with an in-memory HTTP transport and synthetic replies.
This checks native parsing, span contents, token usage, and control comparisons
under changed IDs versus changed content. It makes no inference calls and does
not validate service availability, streaming, billing or a production account.
