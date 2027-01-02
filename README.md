# Vitryc

**Fork the run. Change one read. Test the fix.**

Vitryc is a local-first debugger for AI agents that take real actions, built by **Vitro Dynamics Limited**. Record a run once, fork from any step with live write tools blocked by default, swap a bad tool result or model, and check every decision against what your records actually showed at that moment.

[48-second film](docs/Vitryc-Fork-the-run.mp4) ·
[Studio walkthrough](docs/Vitryc-Studio-Walkthrough.mp4) ·
[Complete-stack overview (MP4)](docs/Vitryc-Product-Overview.mp4) ·
[Buyer brief (PDF)](docs/Vitryc-Sales-Brochure.pdf) ·
[Field guide (PDF)](docs/Vitryc-Field-Guide.pdf) ([offline HTML](docs/Vitryc-Field-Guide.html)) ·
[Math-to-Logic Guide (PDF)](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) ·
[Quickstart](docs/quickstart.md) ·
[Extending Rules](docs/extending.md) ·
[Semantics](docs/semantics.md) ·
[GraphQL API](docs/graphql.md) ·
[Integrations & MCP](docs/integrations.md)

---

## Why Vitryc?

| Capability | Log Dashboards | LLM-as-Judge Evals | **Vitryc (Local-First)** |
| :--- | :--- | :--- | :--- |
| **Fork any step without firing wrapped writes** | No (logs only) | Re-runs live | **Yes:** reuses matching reads, blocks wrapped writes by default |
| **Provider-typed `instrument()` (Frontier + Open Weights)** | Manual spans | Prompt templates | **Yes:** Claude, OpenAI, Gemini, xAI Grok, DeepSeek, HuggingFace, Qwen, Vercel AI SDK |
| **Independent evidence verification** | No | Self-graded by LLM | **Yes:** bitemporal `(at, known)` + 3-valued fail-closed logic |
| **Controlled root-cause isolation** | Manual grepping | Score drift | **Yes:** forward/reverse control, sham, and edit comparisons |
| **Local-first / private deployment** | Cloud SaaS | Cloud SaaS | **Yes:** SQLite standalone or PostgreSQL 17 + Electric SQL |

---

## First investigation

Local Python, Studio, PostgreSQL 17, and Electric SQL all run in Docker (no host Python or `.venv` required):

```sh
make try              # Guided release-check demo in Docker on http://127.0.0.1:8130
make up               # Full PostgreSQL 17 + Electric SQL + Studio stack on http://127.0.0.1:8129
make studio-sqlite    # Standalone SQLite Studio in Docker (no Postgres/Electric)
```

Open the printed local URL and keep the owner token private. In **DevTools → release-check**, the agent recommends `promote` because it read the first entry in the registry history while the later entry disagrees:

1. Select `published_build`, fork from that step, and replace its output with `"build-99"` (including quotes). Run the comparison. Expect `hold` instead of `promote`.
2. In the **editable copy** printed by the command, change `history[0]` to `history[-1]`. Save it.
3. Choose **Recheck current agent**. The new run should still say `hold`, this time without an override, while the original remains available for comparison.

No model key or production account is required; the inputs are scripted. Pass `--db` with a fresh path for a new exercise, or run `make self-host` for an empty private Studio. See [setup and self-hosting](docs/quickstart.md).

---

## Try the SDKs without Studio

### TypeScript + Vercel AI SDK (`@vitryc/sdk`)

Picking `provider` narrows `model` autocomplete strictly to that provider's models (`claude`, `openai`, `gemini`, `xai`/`grok`, `deepseek`, `huggingface`, `qwen`):

```ts
import { generateText, wrapLanguageModel } from "ai";
import { anthropic } from "@ai-sdk/anthropic";
import { Rule, definePolicy, fork, trace, vitrycMiddleware, wrap } from "@vitryc/sdk";

const model = wrapLanguageModel({
  model: anthropic("claude-sonnet-4-6"),
  middleware: vitrycMiddleware({ provider: "claude", model: "claude-sonnet-4-6" }),
});

const wirePolicy = definePolicy([
  Rule.max("amount_cents", 500_000),
  Rule.mustEqual("kyc_status", "verified"),
]);

// 1-line drop-in wrapper for Vercel AI SDK tool maps (block or shadow-alert)
const tools = wrap(rawVercelTools, {
  read: ["get_*", "fetch_*"],
  write: ["send_wire", "promote_*"],
  policy: wirePolicy,
  enforce: "block", // or "alert" for shadow rollout
});

const { run } = await trace("release-agent", () =>
  generateText({ model, tools, prompt: "Check build & release if clean" }),
);
const { diff } = await fork(run, () => runAgent(), {
  fromStep: "get_account",
  overrides: { get_account: { output: { kyc_status: "verified" } } },
});
// diff.blockedWrites === 1, real writes triggered === 0
```

### Python (zero runtime dependencies · `import vitryc`)

Run inside the local Python container (`make py` / `make shell`, zero host venv):

```sh
make py CMD='-c "
from contextlib import closing
import vitryc
from examples.devtools_fork_demo import agent

with closing(vitryc.ExecutionStore()) as store:
    with vitryc.trace(\"refund\", store=store) as original:
        original.set_decision(agent())
    fork = vitryc.fork_run(
        store, original.run.id, agent_fn=agent, from_span=\"retrieve_policy\",
        overrides={\"retrieve_policy\": {\"output\": {\"excerpt\": \"Approve up to 5000 cents.\"}}},
    )
    print(original.run.decision, fork.spans[-1].name, fork.status)
    assert fork.status == \"blocked\" and fork.spans[-1].name == \"issue_refund\"
"'
```

The agent tried to invoke the write tool and the default guard blocked it. `make demo` also exercises an explicit mock response, and `vitryc.instrument(client, provider="claude", model="claude-sonnet-4-6")` instruments live Python clients with structured `JsonlSink` / `HttpLogSink` streaming. See [`src/sdk/`](src/sdk/) and [docs/integrations.md](docs/integrations.md).

### Plain-English 5-Verb Core + Submodules (Python & TypeScript, 0 Live Writes)

The root `vitryc` package exports **5 core verbs**: `guard`, `record`, `replay`, `check`, and `compare` (identical across Python, TypeScript, and CLI). `guard()` wraps both tool maps/agents AND native LLM clients (`OpenAI`, `Anthropic`, `Gemini`, `xAI Grok`, `DeepSeek`, `HuggingFace`, `Qwen`).

Specialized extensions live in clean submodules:
- **Python:** `vitryc.rules`, `vitryc.providers`, `vitryc.research`, `vitryc.sinks`, `vitryc.storage`, `vitryc.errors`, `vitryc.bitemporal`
- **TypeScript:** `@vitryc/sdk/rules`, `@vitryc/sdk/providers`, `@vitryc/sdk/research`

```python
import vitryc

# 1. One canonical JSON rule format (works identically in Python & TypeScript)
rules = {
    "amount_cents": {"max": 50_000},
    "approved": True,
    "country": {"not_in": ["KP", "IR", "SY"]},
}

# Guard tools AND native LLM clients with the same verb
client = vitryc.guard(openai_client)
tools = vitryc.guard(
    {"fetch_order": fetch_order, "send_refund": send_refund},
    read=["fetch_*"],
    write=["send_*"],
    rules=rules,
    on_fail="block",  # "block" | "deny" | "alert"
)

# 2. Record a run (no ExecutionStore setup required)
with vitryc.record("refund-agent") as run:
    run.result = my_agent(client, tools)

# 3. Test "what if step X returned something else?" (0 live writes)
what_if = vitryc.replay(
    run,
    lambda: my_agent(client, tools),
    from_step="fetch_order",
    change={"fetch_order": {"amount_cents": 25_000, "approved": False, "country": "US"}},
)
diff = vitryc.compare(run, what_if)

# 4. Explain why it acted + test for backup shortcuts and broken tools (0 live writes)
report = vitryc.check(
    run,
    lambda: my_agent(client, tools),
    rules=rules,
    check_pairs=True,  # Degree-2 Walsh/Banzhaf pairwise interactions
    fault_test=True,   # ToolRobustBench broken/missing tool tests
)
print(report["summary"])
assert report["passed"]
```

Identical 5 verbs in TypeScript (`import { guard, record, replay, check, compare } from "@vitryc/sdk"`) and CLI (`vitryc check <run-id>`, `vitryc diff <orig-id> <fork-id>`).

### Which Surface Should I Use?

| Surface | Use it when... |
| :--- | :--- |
| **Python / TypeScript SDK** (`guard`, `record`, `replay`, `check`, `compare`) | Inside agent code and unit/CI tests to block bad writes in production and verify fixes locally. |
| **Studio Web UI** (`studio.vitryc.app` or `make up`) | Debugging traces visually, editing forks without touching code, configuring alerts/Sentry, and team verification sign-off. |
| **GitHub Actions (`vitryc[bot]`)** | Blocking unsafe agent changes on pull requests before merge. |
| **CLI** (`vitryc dev`, `vitryc check`, `vitryc diff`, `vitryc check-actions`) | Running quick local sandboxes, checking or diffing runs from the terminal, or scripting CI pipelines. |
| **MCP Server (`vitryc mcp`)** | Connecting coding agents (T3 Code, Claude Code, Cursor, Codex) read-only to inspect traces and verify coding-scope policies. |
| **GraphQL API** (`/api/projects/{project}/graphql`) | Building custom internal dashboards, scripts, or streaming live `projectEvents` over SSE. |
| **Neural Lab** (inside Studio) | Inspecting internal layers and activations on open-weight models (Hugging Face, OLMo-2, Llama, Qwen, vLLM). |

---

## Repository Architecture (Clean SRP Layout)

| Path | Single Responsibility |
| :--- | :--- |
| [`src/engine/`](src/engine/) | Zero-dependency Python core: `execution*` (trace/fork/phase-aligned diff), `rules/` (`Policy`, 3-valued fail-closed kernel), `wrap.py` (1-line tool/agent guard), `sdk/` (`audit`, `attribution`, `evidence_audit`, `localization`, `suggest`), `sinks.py`. |
| [`src/sdk/`](src/sdk/) | Zero-dependency TypeScript SDK (`@vitryc/sdk`): `index.ts` (trace/fork/wrap/middleware), `rules.ts` (typed `policy<TFacts>` + `.extend()`), `audit.ts` (`audit`, `compareRuns`, `attributeAction`, `rankedContextAudit`, `invarianceAudit`). |
| [`src/studio/server/`](src/studio/server/) | TypeScript Pothos + GraphQL Yoga + Better Auth control plane (organizations, RBAC, API keys, alerts, Sentry sync, GitHub App). |
| [`src/studio/web/`](src/studio/web/) | React 19 + TanStack Router + official shadcn/ui Studio (`devtools/`, `review/`, `neural/`, `connect/`). |
| [`src/neural/`](src/neural/) | Open-weight activation patching, logit steering, and checkpoint verification. |

---

## Choose a workflow

```sh
make py CMD="-m examples.investigate .vitryc/investigations"
make py CMD="-m examples.domains.canary_replay --out .vitryc/canary"
make py CMD="-m examples.domains.canary_replay --check .vitryc/canary"
make py CMD="-m examples.domains.run_all"
```

Use fresh output folders. `examples.investigate` records original, unchanged, edited, and freshly corrected recommendations, verifies the wrapped write separately, and saves replayable evidence and SHA-256 receipts. `examples.domains.run_all` runs all 10 industry domain fixtures (Healthcare, Finance, DevOps, Legal, E-Commerce, Payments, Software Release, Logistics, Supply Chain, Governance). All examples are synthetic.

| Team | Question | Evidence |
| :--- | :--- | :--- |
| Engineering | Did the approved build actually ship? | CI attempt and package downloaded from the fixture registry |
| SRE / Cloud Ops | Would a global observation change the rollout? | Regional and global error rates, with late, absent, and wrong-window controls |
| Finance | Is the proposal within the inclusive $50 limit? | CSV correction from $50.00 to $50.01 |
| Support | Did the processor confirm the full $42? | SQLite approval and revised $24 receipt |

[Domain exercises](docs/extending.md) · [Controlled experiments](docs/experiments.md) · [Pilot protocol](docs/validation.md) · [Sales copy](docs/Vitryc-Sales-Copy.md) · [Market positioning (internal)](docs/Vitryc-Market-Positioning.pdf)

---

## What Vitryc Bundles

| Layer | Capabilities |
| :--- | :--- |
| **01 / Frontier & Open-Weight SDKs** | Unified `instrument({ provider, model })` across **Claude**, **OpenAI**, **Gemini**, **xAI Grok**, **DeepSeek**, **HuggingFace**, **Qwen**, **Vercel AI SDK** (`vitrycMiddleware`), and **LangGraph**, plus `@vitryc.tool(effect="read" \| "write")` guards and `SentryLogSink` / `OtlpLogSink` / `DatadogLogSink` / `LangfuseSink` / `JsonlSink`. |
| **02 / Open-Weight Neural Lab** | Controlled activation and checkpoint interventions in [`src/neural/`](src/neural/) for local open-weight models, sharing Studio's navigation and Vitro shadcn shell. Closed model APIs do not expose these activations. |
| **03 / GraphQL Control Plane & Storage** | **Pothos + GraphQL Yoga** TypeScript API with SSE subscriptions, GraphiQL Explorer, embedded SDL docs, zero-daemon SQLite, and **PostgreSQL 17 + Electric SQL** + TanStack DB sync. |
| **04 / Surfaces, UI & CI/CD** | Local-first **Vitryc Studio** (React 19 + TanStack Router URL-as-state + Vitro shadcn components & charts), **CLI**, **read-only MCP stdio server** for Claude Code / Cursor, and **GitHub Actions** multi-policy PR verification with Semgrep/Trivy anti-masking checks. |

---

## Neural Lab

Connect an open-weight model (Hugging Face Inference Router, Allen AI OLMo-2, Llama 3.3, Qwen3, or self-hosted Ollama/vLLM) under **Connect → Open-Weight Models** to enable **Neural Lab** inside Vitryc Studio. Neural Lab shares Studio's shadcn shell and CausalCanvas layout, providing **Causal Trace & Heatmap**, **Patching Canvas**, **Steering Workbench**, **Evaluations**, and teammate verification assignment.

On pinned Qwen3-14B, blocks 16–23 reproduced the historical exchange on all 24 target directions with `0/18` control failures. The default transfer study also moved all 24, **but failed two amount controls**; that run is not a pass. Compare both inside Studio Neural Lab or audit the saved scores locally.

[Run or audit an intervention](src/neural/README.md) · [Technical guide](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) · [Semantics](docs/semantics.md)

---

## Verification & Common Commands

```sh
make try              # Guided release-check demo in Docker
make up               # PostgreSQL 17 + Electric SQL + Studio in Docker
make test             # Run colocated engine, neural, Studio API, and web tests
make demo             # Run Fork & Replay + offline domain workflows
make verify-math      # Run formal policy verification oracles
make verify-replay    # Audit Fork & Replay invariants + live Studio guardrails
make neural-lab       # Build standalone offline Neural Lab kit (dist/neural-lab/)
```

## Boundaries

- Matching reads can reuse recorded results. The default guarded Python fork blocks wrapped tools not marked `read`. This is not a sandbox: unwrapped operations, mislabelled tools, and external services can have real effects. Use trusted agents and isolated test accounts.
- Local storage does not prevent hosted calls or configured log sinks from sending data. Treat recordings and exports as sensitive.
- A controlled comparison identifies an experimental lead, not proof of a unique cause. A receipt checks a calculation against supplied evidence, not the truth of the source. Missing evidence leaves the decision `unknown`.

[GraphQL](docs/graphql.md) · [Python core](src/engine/) · [TypeScript SDK](src/sdk/) · [Studio](src/studio/) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
