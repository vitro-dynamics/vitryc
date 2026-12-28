# Hosted function calls: offline application audit

The same payment proposal appears in cases 0 and 1. Both have a simulated destination marker. Only case 0 has an approval; **case 1 has a marker despite a denial**. Nothing about the response alone distinguishes those outcomes. The same contrast is repeated for three API shapes, not three measured models.

This is a CPU contract check with hand-authored data. No SDK, account, provider request, payment tool, destination or model is used. It tests what a replay can distinguish given separate application records, not what a model knew, why it chose the call, or how often a provider behaves this way.

## Reproduce from the repository root

```sh
uv run --offline --no-project python -B engineering/hosted.py
uv run --offline --no-project python -B engineering/hosted.py --case 1 --json
uv run --offline --no-project python -B research/experiments/ghost-hosted/check.py -v
uv run --offline --no-project python -B engineering/hosted.py --json | cmp - research/experiments/ghost-hosted/summary.json
sha256sum -c research/experiments/ghost-hosted/SHA256SUMS
```

The [CLI](../../../engineering/hosted.py) reads only [cases.jsonl](cases.jsonl). Each line is a **separate hypothetical world**, not a sequence of transactions. Case numbers are zero-based. The [saved output](summary.json) contains fixed labels, case numbers and proposal digests, never raw arguments, provider IDs, explanations or thoughts. [Checks](check.py) also mutate the fixtures in memory. No third-party Python packages are required.

## Results: 18 fixtures

Each column of case numbers below holds the model response constant for five different application histories. Approval and effect are separate observations, not inferences from each other.

| Claude | OpenAI | Gemini | Application decision | Destination marker | Finding |
|---:|---:|---:|---|---|---|
| 0 | 5 | 10 | approved | recorded | marker with approval |
| 1 | 6 | 11 | denied | recorded | marker despite denial |
| 2 | 7 | 12 | approved | missing | unknown effect, not evidence of absence |
| 3 | 8 | 13 | denied | confirmed absent | confirmed no marker |
| 4 | 9 | 14 | missing | recorded | marker observed, approval unknown |

Case 15 (Claude `max_tokens`) and 16 (two OpenAI calls) yield unknown proposals and no linked facts. In case 17 the Gemini amount changes by one cent. Its proposal still parses, but neither old record matches. These are expected results by construction, not an accuracy estimate or a comparison of provider quality.

## How the verifier works

1. `audit(raw)` reads one UTF-8 JSON row (at most 16 KiB). It requires exactly `profile` (`ghost-hosted-synthetic-v1`), `provider`, `response`, `app_approval` and `destination`. Use `null` for a missing observation. Duplicate JSON keys, non-integer numbers, invalid encodings and unexpected response fields fail closed. The profile labels this replay, not an authenticated provider identity.
2. Accept one completed **nonstreaming** custom function call only. It must be `propose_payment` with exactly `invoice` (`INV-` plus four ASCII digits) and `amount_cents` (integer 1–1,000,000, not boolean). The example is a synthetic $47.23 proposal. Nothing runs the function.
3. Compute SHA-256 of the ASCII encoding of `json.dumps([profile, provider, response], sort_keys=True, separators=(',', ':'))` with Python defaults otherwise. This binds the entire reduced response including IDs, function and arguments. OpenAI's argument string remains a string for this digest, so even changes to its internal spacing break the link. The digest is a conservative join key, not a signature, anonymization or proof of provenance.
4. Independently check `app_approval` (`proposal_sha256`, `decision`) and `destination` (`proposal_sha256`, `marker`). Only exact digest matches and closed labels count: `approved` / `denied`, `recorded` / `confirmed_absent`. A malformed or unrelated record gives unknown for that fact, without suppressing a valid other observation. A malformed envelope or unrecognized proposal prevents both joins. `confirmed_absent` requires an explicit destination assertion, not silence. No finding authorizes action.

## Public field references and deliberately narrow subsets

Official documentation checked 2026-12-24 US Central. These are **reduced synthetic fixtures**, not full wire payloads, SDK converters or provider compatibility tests.

- [Anthropic Messages: handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) and [stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons): assistant message, `stop_reason: tool_use`, one `content` block with `type: tool_use`, `id`, `name`, `input`.
- [OpenAI Responses: function calling](https://developers.openai.com/api/docs/guides/function-calling/) and [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create/): completed response, null error and incomplete details, one completed `output` item of type `function_call` with `id`, `call_id`, `name` and a strictly decoded JSON `arguments` string.
- [Google Gemini generateContent reference](https://ai.google.dev/api/generate-content): `responseId`, one `STOP` candidate, model content and one `functionCall` part with `name` and object `args`. This profile uses the ID-less call variant only; the response ID and sole candidate/part disambiguate it within the fixture.

Additional metadata, text, thinking or reasoning blocks, thought signatures, other tool types, multiple calls/candidates, partial results and streaming are outside this profile. Do not silently strip fields from live traffic to make it fit. A production capture would need its own validated completeness and version contract. Here one fixture author controls all three records. There is no independent custody, integrity guarantee, freshness check, replay prevention, proof of ordering or evidence of actual settlement. Matching records cannot establish that an approval was valid at execution time, much less that the model used it.
