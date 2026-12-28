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

During a fork without `allow_side_effects=True`, no step labelled `write` or `external` runs. That holds in nested `trace()` calls, nested forks, threads and contexts kept from an earlier fork, and nothing inside the fork can turn writes back on. If an agent hides the resulting exception, the run still ends as `blocked`, or as `error` if it then fails for another reason. A nested fork is a separate run and reports its own block.

### A fork needs a process to itself

Python cannot tell which fork a thread is working for, so the guard blocks every labelled write in the process while the fork runs. To keep that from hitting unrelated work, `fork_run` takes `isolation`:

| `isolation` | Where the fork runs | Use it when |
| --- | --- | --- |
| `"alone"` (default) | In this process. Refused with `ForkUnavailable` if any other thread or worker process is alive. | Scripts and tests |
| `"process"` | In a new Python process, guarded from startup until it exits. | Servers, notebooks with an importable agent, anything with threads. Studio always uses this. |
| `"shared"` | In this process, whatever else is running. Unrelated labelled writes fail until the fork ends, and they mark it `blocked`. | Nothing else here needs to write |

Worker processes (`multiprocessing` and process pools) are refused inside every guarded fork.

With `"process"`, the agent and any `redact` function must be at the top level of an importable module, not a closure, a lambda or something defined in a notebook. Its modules are imported afresh, so it sees none of this process's in-memory state, and any code they run on import runs again. `on_event` is your code, so it runs in this process, unguarded, when the fork ends. An exception that isn't a Python builtin arrives as `ReplayedStepError`, because rebuilding the agent's own exception here would run its code outside the guard. Studio answers 422 when a registered runner cannot be imported.

### Label every tool

`effect` must be `read`, `write` or `external` (`unknown` means the same as leaving it out). Anything else raises `ValueError` where the tool is defined.

**Changed:** a tool with no `effect` used to count as `read`. It still runs normally, but it is recorded as `unknown` and a guarded fork blocks it. If a fork that used to work now stops at such a tool, add `effect="read"` if it is safe to repeat. The same applies to `TraceSession.step()`.

### What it does not stop

The guard is not a sandbox. `"process"` is the strongest mode, because leftover threads end with the process. These can still write:

- Code that isn't wrapped in `@vitryc.tool`, or that is wrongly labelled `read`. This includes work done when a module is imported.
- Tools seen only through the LangChain recorder, which observes calls and cannot block them.
- Programs started with `subprocess` or `os.exec`, and subinterpreters. With `"process"`, those that use Vitryc inherit the guard unless the agent has cleared `VITRYC_GUARDED_FORK` from the environment. With the other two they are not guarded.
- Work handed to something outside the fork that does it later or elsewhere, such as a job queue, another service or, with `"shared"`, a worker thread or process that already existed.
- Work that outlives the fork:
  - With `"process"`, its threads end with it. A child made with `os.fork` stays guarded.
  - With `"alone"`, threads it leaves running stay blocked for good. A thread or process *they* start afterwards is not, even from a nested fork that is still running. Nor is a thread started with the low-level `_thread` module.
  - With `"shared"`, threads it leaves running can write once it ends, because they can't be told from unrelated ones.
  - With either of those, a generator, callback or cleanup hook (`atexit`, `__del__`) that runs after the fork is not blocked.
- A write tool that hands back its work instead of doing it, if it was called before the fork and the work runs inside it. That means generator functions, async generators and plain functions that return a coroutine. Ordinary `async def` tools are checked when awaited.

Three limits on replay, none of which lets a write through: steps run in worker threads are not recorded, so their reads run again; overlapping `async` steps that contain other steps may run again instead of being replayed; and an `async` step that is cancelled is not recorded.

A fork stores new steps unredacted unless you pass `redact` to `fork_run` or the agent opens its own redacting `trace()`.

### How it is checked

- `check_replay_math.py` compares the shipped engine with an independent model on 119,016 forks, including threads, nested forks and captured contexts in combination.
- `check_replay_live.py` forks through a live Studio, including forks and unrelated writes at the same time.
- `check_guard_removal.py` removes each of 23 guards from a copy of the source and requires the tests to fail.
- `prove_integrity.py` (Z3) checks the rules as written down. It does not import Vitryc, so it says nothing about whether the code follows them.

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
