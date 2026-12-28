# Vitryc Developer Debugging Validation Protocol

**Core product hypothesis:** When an AI agent makes an unexpected or hard-to-explain decision, **Vitryc DevTools** (full-payload step inspection + deterministic **Fork & Replay** with side-effect guardrails + bitemporal **Evidence Verification**) lets a developer diagnose, reproduce, and verify a fix measurably faster and more safely than their existing logs/reruns workflow.

---

## Three Inspection Levels (Honest Capability Boundaries)

| Level | Visibility | Supported Models |
| --- | --- | --- |
| **Agent** | Prompts, retrieved context, tool args/results, latency, tokens, evidence status | Any instrumented open or closed model |
| **Model** | Generation parameters, token counts, provider response metadata | Exposed by OpenAI / Anthropic / LangGraph SDKs |
| **Neural** *(Optional, `lab/neural/`)* | Activations, KV-cache exchange, attention-head interventions, sensitivity sweeps | Local open-weight PyTorch models only — never fabricated for closed APIs |

---

## What the Replay Guard Covers

During a fork without `allow_side_effects`, a step marked `effect="write"` or `"external"` does not run, including inside nested `trace()` calls, nested forks and worker threads. `lab/verification/check_replay_math.py` and `check_replay_live.py` check this against the shipped engine and a live Studio.

The guard is not a sandbox. It does **not** stop:

- Side effects in code that isn't wrapped in `@vitryc.tool`, or is marked `read`.
- Tools seen only through the LangChain recorder, which observes calls and cannot block them.
- A background worker thread that keeps running after the fork has already ended.

A write called outside any `trace()`—or inside a separate thread's `trace()`—elsewhere in the same process is also blocked while a guarded fork is running, because its origin cannot be determined. Run forks in a separate process from production traffic. A fork stores new steps unredacted unless you pass `redact` to `fork_run` or the agent opens its own redacting `trace()`.

---

## Validation Session Protocol (5+ Independent Agent Developers)

1. **Setup (Unassisted):** Give the participant a real broken multi-step agent (or one of their own failing runs) + `pip install -e .` / `make setup`. Record setup minutes and every blocker without intervening.
2. **Task:**
   - Open the recorded failure in **Vitryc Studio → DevTools**.
   - Identify which step caused the bad decision (bad retrieval, stale policy, wrong tool output, or model error).
   - **Fork** from that step, inject a controlled override, verify that upstream read tools replay from cassette and write tools stay blocked by default, and compare Original vs. Fork (decision, tokens, latency, evidence finding).
   - Export or query the finding via REST or GraphQL (`GET /graphql/schema` + `POST /graphql`).
3. **Metrics Recorded (Paired vs. Control Workflow):**
   - **Time to first root-cause diagnosis** (seconds)
   - **Time to reproducible minimal fork** (seconds)
   - **Time to verified fix without collateral regression** (seconds)
   - **Unintended live side effects during debugging** (must be `0`)
   - **Diagnostic accuracy** (verified against ground truth)
   - **Voluntary repeat usage** within 7 days on their own agent project

## Exit Gate Before Hosted Commercial Rollout

Proceed to hosted multi-user Electric Cloud / Team features only if:
- ≥ 4 of 5 developers complete setup and their first Fork & Diff unassisted.
- Median time-to-fix improves by **≥ 25%** over their baseline workflow with **zero** missed regressions or live side-effect leaks.
- At least 2 teams actively integrate Vitryc into their weekly debugging loop.
