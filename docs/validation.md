# Vitryc Developer Debugging Validation Protocol

**Core product hypothesis:** When an AI agent makes an unexpected or hard-to-explain decision, **Vitryc DevTools** (full-payload step inspection + deterministic **Fork & Replay** with side-effect guardrails + bitemporal **Evidence Verification**) lets a developer diagnose, reproduce, and verify a fix measurably faster and more safely than their existing logs/reruns workflow.

---

## Three Inspection Levels (Honest Capability Boundaries)

| Level | Visibility | Supported Models |
| --- | --- | --- |
| **Agent** | Prompts, retrieved context, tool args/results, latency, tokens, evidence status | Any instrumented open or closed model |
| **Model** | Generation parameters, token counts, provider response metadata | Exposed by OpenAI / Anthropic / LangGraph SDKs |
| **Neural** *(Optional, `src/neural/`)* | Activations, KV-cache exchange, attention-head interventions, sensitivity sweeps | Local open-weight PyTorch models only — never fabricated for closed APIs |

---

## What the Replay Guard Covers

**Time limit.** A guarded subprocess has 600 seconds by default, including startup.
Set `VITRYC_FORK_TIMEOUT_SECONDS` to a positive number up to 86400 on the host.
On timeout Vitryc stops the child (and its process group on POSIX) and reports the
missing result. This is not a sandbox; already completed external calls are not undone.

**The guarantee.** A fork without `allow_side_effects=True` runs in a new Python process. In that process, from startup until it exits, a function wrapped with `@vitryc.tool` does not run unless it is labelled `read`. It is blocked in nested `trace()` calls, nested forks, threads, `async` code and children made with `os.fork`, while the agent is being imported, and during cleanup. `multiprocessing` workers can't be started the normal way. Steps recorded with `TraceSession.step()` follow the same rule.

**What it doesn't cover.** The guard is not a sandbox, and it doesn't mean a fork can never write. In a fork's own process, these still can:

- Code that isn't wrapped with `@vitryc.tool`, including code that runs on import, or that calls the original function behind a tool.
- A tool wrongly labelled `read`.
- Tools seen only through the LangChain recorder, which observes calls and can't block them.
- Another program or Python interpreter the agent starts. If it uses Vitryc, it inherits the guard through the `VITRYC_GUARDED_FORK` environment variable, but not if the agent clears that variable or passes a clean environment. This includes starting a worker process through `multiprocessing`'s internals.
- Work handed to something outside the fork, such as a job queue or another service.
- An agent that deliberately changes Vitryc's own internals.

Your own process is not guarded by a fork that runs separately. Preparing the fork (pickling the agent, overrides and `redact`) and `on_event` both run there.

If an agent hides a blocked write during the run, the run still ends as `blocked`, or as `error` if it then fails for another reason. Some blocks are not reported on the run, which can then end as `ok`: those hidden while the agent is imported, in an `os.fork` child or another program, or in a thread still running when the fork ends. A nested fork is a separate run and reports its own block.

### What a fork needs

The agent and any `redact` function must be at the top level of an importable module, not a closure, a lambda, or something defined in a notebook or the script you run. Otherwise `fork_run` raises `ForkUnavailable` and Studio answers 422. The fork:

- imports its modules afresh, so it sees none of your process's in-memory state, and code they run on import runs again;
- sends its events to `on_event` when it ends, not as they happen;
- reports an exception by its type name and text. Most Python builtins arrive as that type. Anything else arrives as `ReplayedStepError`, because rebuilding the agent's own exception in your process would run its code unguarded.

### `unsafe_in_process=True` is not a safety boundary

This opt-in runs the fork in your process, for closures and notebooks where a separate process isn't possible. Use it only when an accidental write would do no harm. It blocks labelled and unlabelled tools in the whole process while the fork runs, so unrelated writes fail too and mark the fork `blocked`. Beyond the limits above, these can write:

- Anything the fork leaves for later, once it ends: threads still running, an `async` tool called but not yet awaited, and callbacks or cleanup hooks (`atexit`, `__del__`) that run after it.
- Threads and worker processes that already existed, if the fork hands them work they do later or elsewhere.
- A worker process whose `start` function was saved before the fork, for example `start = Process(...).start`.
- A tool called before the fork that hands back its work instead of doing it, if that work runs inside the fork: a generator, an async generator, or a plain function that returns a coroutine.
- Programs the fork starts. They don't inherit the guard.

`allow_side_effects=True` turns the guard off, and that fork also runs in your process.

### Label every tool

`effect` must be `read`, `write` or `external` (`unknown` means the same as leaving it out). Anything else raises `ValueError` where the tool is defined.

**Changed:** a tool with no `effect` used to count as `read`. It still runs normally, but it is recorded as `unknown` and a guarded fork blocks it. If a fork that used to work now stops at such a tool, add `effect="read"` if it is safe to repeat. The same applies to `TraceSession.step()`.

### Limits on replay

None of these lets a blocked tool run: steps run in worker threads are not recorded, so their reads run again; overlapping `async` steps that contain other steps may run again instead of being replayed; and an `async` step that is cancelled is not recorded.

A fork stores new steps unredacted unless you pass `redact` to `fork_run` or the agent opens its own redacting `trace()`.

### How it is checked

- `src/engine/sdk/verify_replay_math.py` compares the shipped engine with an independent model on 119,016 forks, including threads, nested forks and captured contexts in combination. For speed it uses in-process forks, so it checks the rules both modes share, not the separate process.
- `src/engine/sdk/test_fork_guard.py` tries 16 ways to write from a fork's own process, plus all of them while the agent is being unpickled and during cleanup, and checks that each one does write when nothing stops it.
- `src/studio/verify_replay_live.py` forks through a live Studio, including forks and unrelated writes at the same time.
- `src/engine/sdk/verify_guard_removal.py` removes each of 18 guards from a copy of the source and requires the tests to fail.
- `src/engine/sdk/verify_integrity.py` (Z3) checks the rules as written down. It does not import Vitryc, so it says nothing about whether the code follows them.

---

## Validation Session Protocol (5+ Independent Agent Developers)

1. **Setup (Unassisted):** Give the participant a real broken multi-step agent (or one of their own failing runs) + a clean checkout. Use Docker Compose with `make up` or `make try` (editable exercise; [private runner instructions](../README.md#first-investigation)). The SDK alone does not include the Studio UI. Record setup minutes and every blocker without intervening.
2. **Task:**
   - Open the recorded failure in **Vitryc Studio → DevTools**.
   - Identify which step caused the bad decision (bad retrieval, stale policy, wrong tool output, or model error).
   - **Fork** from that step, inject a controlled override, verify that upstream read tools replay from cassette and write tools stay blocked by default, and compare Original vs. Fork (decision, tokens, latency, evidence finding).
   - Export or query the finding via REST or GraphQL (`GET /api/projects/{id}/graphql/schema` + `POST /api/projects/{id}/graphql` with the local bearer token; get the project ID from `GET /api/me`).
3. **Metrics Recorded (Paired vs. Control Workflow):**
   - **Time to first root-cause diagnosis** (seconds)
   - **Time to reproducible minimal fork** (seconds)
   - **Time to verified fix without collateral regression** (seconds)
   - **Unintended live side effects during debugging** (must be `0`)
   - **Diagnostic accuracy** (verified against ground truth)
   - **Voluntary repeat usage** within 7 days on their own agent project

Use two unfamiliar matched tasks per participant, reversing tool and task order across participants. Use their existing debugger, not an artificially weak baseline. Set the time limit, answer key, missing-evidence case and regression checks before starting. Record failed attempts, setup costs, help and false diagnoses; do not drop incomplete pairs to claim a speed win. The scripted refund example teaches the UI, not policy comprehension or diagnostic performance.

## Three-team matched pilot

This is a plan, **not a measured speedup**. First observe three unfamiliar developers getting from a clean checkout to a useful fork. Record time, help and blockers. Don't recruit the same people as new users in the following study.

1. In an approved, private workspace run `.venv/bin/python -m examples.evaluation.pilot prepare pilot.json`. Use aliases only. Keep the re-identification key, source records and scoring key outside the repo. Do not commit the filled file.
2. Recruit three teams with two engineers each. Take ten consecutive closed, redacted incidents per team, mapping them in order to A-01 … C-10. Include missing evidence. Freeze the incident list, permitted tools, cutoffs, identical time limit in seconds, regression tests, answer key and rule for sustained weekly use **before** sessions. If the sample has no missing-data cases the gate remains unmet.
3. Each case goes to two independent reviewers, one per workflow. The plan alternates assignments so each reviewer uses both workflows five times, never seeing a case twice. No sharing answers. Existing means the team's real baseline, including logs, debugger and SQL. Use trusted code, test doubles for writes and no production accounts.
4. Record setup time and unassisted first fork for each reviewer. Record elapsed seconds to a verified decision and fix, completion, accuracy, unsupported clearances, missed regressions and live effects for **both** arms. An independent reviewer scores against the frozen key, including appropriate abstention. A failed or abandoned attempt counts as incorrect and incurs the full time limit. Report help, first diagnosis and reproduction times in session notes. Record weekly integration only after the observation period.
5. Run `.venv/bin/python -m examples.evaluation.pilot score pilot.json`. Exit 2 rejects missing data or changed assignments; 1 means criteria unmet; 0 means the recorded criteria passed. The comparison is the reduction in pooled median seconds relative to the baseline, with setup reported separately. It is descriptive, not a confidence interval or a claim about other customers.

Require five of six unassisted first forks, two weekly teams, at least 25% lower median time, no accuracy loss, no unsupported clearances or missed regressions in Vitryc, and no live side effects in either arm. Passing does not authorize a release or replace independent review of the underlying observations.

## Exit Gate Before Hosted Commercial Rollout

Proceed to hosted multi-user Electric Cloud / Team features only if:
- ≥ 4 of 5 developers complete setup and their first Fork & Diff unassisted.
- Median time-to-fix improves by **≥ 25%** over their baseline workflow with **zero** missed regressions or live side-effect leaks.
- At least 2 teams actively integrate Vitryc into their weekly debugging loop.
