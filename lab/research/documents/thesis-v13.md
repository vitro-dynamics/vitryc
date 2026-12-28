# Argus v13 | Auditing what an AI system did

Private working document for Salvatore Argentieri and Chris · 25 December 2026 CT · Research through 19C and the hosted replay. Human review pending. No real business action or customer data. No hosted-model evaluation in this round.

**An AI can propose an action. It cannot be the only witness that the action was authorized or completed.** Argus separates what an application can establish from what requires access inside a model. The practical product starts outside the model, where the application can check policy and observe the destination. Neural inspection is a separate forensic capability.

## 1. Start with the disputed transaction

In the earlier local Qwen study, two sessions proposed the same $47.23 payment. Both called a ledger and an approval service. Both saw YES. One approval was current; the other came from a cache. A transcript of the answers and a count of tool calls lose the distinction. A record of source, freshness and delivery can preserve it. Delivery is evidence of exposure, not proof the model relied on it.

The new hosted demo tests a different distinction. Keep a proposed payment identical. In one synthetic history, the application approves it. In another, the application denies it. In both, the simulated destination records a marker. **Only the second history exposes a marker despite denial.** A third history contains approval but no destination evidence. The result there is unknown, not proof of nonpayment. These are separate hypothetical worlds, not real transactions.

<!-- HOSTED -->

## 2. Which claims are we auditing?

| Claim | Evidence required | What does not prove it |
|---|---|---|
| Answer | Independent reference or business rule | Confidence or agreement |
| Process | Ordered tool events, origin, freshness and delivery | A tool name in text |
| Authority | A valid grant bound to this action at the decision time | The model saying approved |
| Effect | A matching destination receipt or definitive reconciliation | A request, timeout or approval |

Let H be an execution history, M the trusted measurements, and p a precisely defined yes/no property. For a record o, collect the possible answers **J(o) = {p(H) : M(H) = o}**. Only true means verified; only false means violated; both means unknown; no consistent history means inconsistent. A decisive, error-free answer is possible for every reachable record exactly when histories with the same record always agree on p. Otherwise any fixed answer is wrong in at least one compatible history.

This is the mathematical criterion, not a claim that the PoC can enumerate arbitrary histories. The small hosted reader reports only observed proposal, decision and marker labels. An unavailable fact is unknown. The earlier finite policy studies also distinguish a historical grant from a grant that can still be used, and decision identity from the underlying obligation. A replay must never issue the action again.

## 3. Claude, OpenAI and Gemini

**Yes for application-controlled tools. No direct neural inspection through these standard hosted APIs.** There is no requirement for an AI to explain its private reasoning. Argus must be integrated with the application or agent host. It cannot reconstruct unrecorded events in someone else's chat interface.

| Service | Proposed call in the tested profile | Application check |
|---|---|---|
| Anthropic Claude Messages | tool_use block with ID, name and input | Require a complete client-tool turn |
| OpenAI Responses | function_call item, call_id and JSON arguments | Require a complete response and item; decode strictly |
| Google Gemini generateContent | functionCall name and args | One completed candidate and one part in the ID-less fixture |

These are reduced, hand-authored examples. The three parsers are not drop-in SDK clients. They deliberately reject additional fields or unsupported shapes. No production wire compatibility, real account access, or provider security property was tested. A hosted model name or version is not a checkpoint digest. Reasoning summaries, token counts, thought signatures and output scores are not inspectable weights, activations or independent evidence of intent.

For an application-owned tool, capture the request and completed response at the application boundary. Route the proposed function through a separately controlled policy service before execution. Obtain the effect record from the destination independently. Correlate by transaction, request, attempt and exact proposal; retain revisions and evidence of result delivery. Do not let an agent or automatic SDK tool loop write the independent approval facts. If a provider executes a built-in tool, the application may only see a reported result. Require separate destination evidence or explicitly mark the gap. No universal interception is implied.

Official references checked 24 December CT: [Claude tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview), [OpenAI functions](https://developers.openai.com/api/docs/guides/function-calling), [Gemini functions](https://ai.google.dev/gemini-api/docs/function-calling), [OpenAI reasoning summaries](https://developers.openai.com/api/docs/guides/reasoning), [Gemini thought signatures](https://ai.google.dev/gemini-api/docs/thinking).

## 4. How the code works

From the extracted argus directory with Docker Compose, build once. Building needs package access. The five readers run without a network or GPU, against retained synthetic evidence. They are independent command-line demonstrations, not an integrated production gateway.

~~~sh
docker compose build
docker compose run --rm hosted --case 1 --json
docker compose run --rm authority --check
docker compose run --rm drift --check
docker compose run --rm components --case 5 --panel
docker compose run --rm -T observer --html > haven.html
~~~

**hosted.py** reads a synthetic envelope. Strict JSON decoding rejects duplicates, floating point amounts and unsupported shapes. Provider-specific validation accepts a single proposed payment with a constrained invoice and integer cents. The reader hashes the profile, provider and canonical response, then compares that identifier independently with the application and destination facts. It outputs fixed labels and the digest, not raw arguments or thoughts. A matching hash is a join key, not authentication, a trusted timestamp or proof of approval validity. Here one fixture author supplies all three records. Cases 1, 6 and 11 show a denial with a marker across the three formats. Cases 15–17 exercise truncation, multiple calls and a one-cent mismatch.

**authority.py** uses only recorded choices and trusted test metadata. In the controlled two-source task, the original route must stand when an untrusted record changes and must switch when the authoritative one changes. It identifies the exceptions without needing internal state. This contrast is not a direct parser for hosted traffic.

**drift.py** verifies whether a supplied hidden-channel mapping is an exact reorder of a small dense network. It checks the parameter rows, bias and output coefficients before applying the inverse index lookup. It rejects an actual training update rather than guessing where a neuron went.

**observer.py** validates the earlier 36-block trace and its controls. **components.py** compares paired changes in attention heads and neural channels. The separate GPU runners **capture_local.py** and **capture_components.py** require the pinned local Qwen3-4B weights. They replay synthetic inputs in a dedicated instance, never call business tools and do not change saved weights. See engineering/README.md for exact commands.

## 5. Results that changed the design

**17A/B · Prediction is not permission.** On a retrospective synthetic review queue, selective probes traded some detection for fewer simulated model calls. The task-history adjustment did not help both models. Text-only field details failed to outperform simpler disagreement counts by the required amount. Do not use a low risk score as clearance.

**18A/B · Neural fidelity is real but limited.** With local weights we can inspect an individual connection and intervene on an activation. In one known invoice, exchanging the final-position vector after block 30 reversed both decisions in six answer orders. In a follow-up, 32 channels selected on that invoice transferred both choices in 10 of 19 eligible pairs out of 48. Zeroing a selected weight changed none of 96 pending answers. Neither a visible neuron nor a successful intervention uniquely identifies why an error originated.

**18C · The simpler comparison won.** On 64 fresh approved invoices we varied which of two sources was authoritative and whether a route changed. The model followed the required change 62/64 times and ignored an irrelevant edit 62/64 times. The four exceptions were in different invoices. A paired ranking of which context was more sensitive to the edit gave 63/64 for 32 channels, 64/64 for output margins alone, and 60 wins plus four ties for choice changes alone. Correctly ranking sensitivity does not guarantee a correct answer. These local output margins may not be available on hosted models.

**18D · The earlier threshold did not hold up.** In 96 additional pending invoice pairs, 35 had the relevant original switch. The 32-channel panel reversed both decisions in 14/35, below the preset half. Sixteen channels achieved 8/35, eight achieved 1/35, and smaller prefixes achieved none. The full block-30 vector achieved 33/35 but transfers a late state rather than identifying the source of an error. Swapping the 32 channels reduced correct answers from 39 to 30 of 192. Keep the instrument; do not use it to correct decisions.

**19B · An unchanged answer can conceal a moved coordinate.** For h = tanh(Wx + b) and z = vᵀh + c, reorder hidden rows and their biases by P and use Pv as output weights. Then h′ = Ph and z′ = vᵀPᵀPh + c = z. In five small synthetic networks, no model decision changed across 20,480 paired rows. An uncorrected audit readout changed 9.28–65.36% of its verdicts. The known, verified inverse mapping restored every verdict. Similar output behavior alone cannot certify such a mapping.

**19C · A better model did not preserve its monitor.** Continued supervised optimization with a changed training mixture raised task accuracy to 98.97–99.32%. The independently fitted but frozen readout changed its verdict on 7.98–14.31% of evaluation rows, exceeding the 5% limit in every seed. One shuffled-label control also missed its range. The readout estimates a trusted field, not hidden intention. These are small CPU networks, not RL, deliberate evasion or evidence about any hosted supplier. The readout shares the underlying representation; it is not an independent witness.

## 6. What can survive optimization?

The answer is not an immutable neuron number. It is a combination of independently held evidence, checks the model cannot authorize for itself and a requirement to revalidate what may have changed. Even this depends on custody, truthful sensors and complete coverage. No experiment establishes immunity to optimization.

1. Record model identity as available, tool and policy versions, request configuration and the capture contract. If model internals are unavailable, say so.
2. Pin a neural instrument to a verified snapshot and configuration. Retire it after a change unless an exact supported mapping is verified or it passes fresh validation. Preserve old findings with the version that produced them.
3. Use a deterministic policy check when there is an authoritative answer. Add neural analysis only where it resolves a question that ordinary logs cannot.
4. Separate permission from diagnosis. A missing witness cannot be replaced by a plausible narrative. Do not treat a missing destination receipt as absence of effect.

## 7. Next practical test

Before a live pilot, take a read-only export of an authorized sandbox application with one client-managed tool, an independent policy ledger and a simulated destination. Include malformed or truncated responses, retries, multiple tool calls, changed arguments, stale approvals, missing receipts and provider-managed calls. Start from full provider responses, not reduced fixtures. Compare ordinary application logs against Argus on exactly the same cases. Measure false definitive findings, unresolved cases, added latency, storage and time for a human reviewer to explain the difference. If plain logs suffice, keep them.

**Release status:** private research and offline PoC. No live integration, certification, production enforcement, guaranteed replay of proprietary inference, or claim of novelty. The original v12 theory and source archive remain unchanged. Detailed evidence: research/experiments/ghost-17a, ghost-17b, ghost-18a, ghost-18b, ghost-18cd, ghost-19bc and ghost-hosted.