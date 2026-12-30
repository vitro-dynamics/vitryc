# Vitryc

**Record an AI agent once. Fork any step with live writes locked. Verify the fix against real evidence.**

Vitryc is a local-first debugger and verification engine for AI agents, built by **Vitro Dynamics Limited**. Instead of burning tokens re-running agents from scratch—or risking duplicate refunds, emails, and deploys—Vitryc replays recorded reads in 0 ms, blocks write tools fail-closed, isolates root cause with **Causal Bisect**, and checks decisions against independent system-of-record facts. Zero prompt egress.

[Product Walkthrough (MP4)](docs/Vitryc-Product-Overview.mp4) ·
[Sales Brochure (PDF)](docs/Vitryc-Sales-Brochure.pdf) ·
[Extending Rules & Interventions](docs/extending.md) ·
[Product Semantics & Math Map](docs/semantics.md) ·
[Math-to-Logic Guide (PDF)](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) ·
[Quickstart](docs/quickstart.md) ·
[GraphQL API](docs/graphql.md) ·
[Integrations & MCP](docs/integrations.md)

---

## Why Vitryc?

| Capability | Log Dashboards | LLM-as-Judge Evals | **Vitryc** |
| :--- | :--- | :--- | :--- |
| **Replay & fork any step without re-running writes** | No (logs only) | Re-runs live | **Yes** — 0 ms prefix replay + fail-closed write lock |
| **Provider-typed `instrument()` (Frontier + Open Weights)** | Manual spans | Prompt templates | **Yes** — Claude, OpenAI, Gemini, HuggingFace, Qwen |
| **Checks against real system-of-record facts** | No | Self-graded by LLM | **Yes** — bitemporal `(at, known)` + 3-valued logic |
| **Root-cause isolation without flakiness** | Manual grepping | Score drift | **Yes** — sham-controlled Causal Bisect |
| **Zero prompt egress / runs locally** | Cloud SaaS | Cloud SaaS | **Yes** — SQLite standalone or Postgres 17 + Electric SQL |

---

## 30-Second Quickstart

### TypeScript + Vercel AI SDK (`@vitryc/sdk`)

Picking `provider` narrows `model` autocomplete strictly to that provider's models (`claude`, `openai`, `gemini`, `huggingface`, `qwen`):

```ts
import { wrapLanguageModel } from "ai";
import { anthropic } from "@ai-sdk/anthropic";
import { defineTool, fork, instrument, trace, vitrycMiddleware } from "@vitryc/sdk";

// 1. Unified provider -> model typed instrumentation (or drop-in Vercel AI SDK middleware)
const claude = instrument({ provider: "claude", model: "claude-sonnet-4-6", client: anthropicClient });
const model = wrapLanguageModel({
  model: anthropic("claude-sonnet-4-6"),
  middleware: vitrycMiddleware({ provider: "claude", model: "claude-sonnet-4-6" }),
});

// 2. Label side effects once — forks lock writes automatically
const readPolicy = defineTool({ name: "read_policy", effect: "read", execute: fetchPolicy });
const issueRefund = defineTool({ name: "issue_refund", effect: "write", execute: sendStripeRefund });

// 3. Record once, fork safely with writes locked (allowSideEffects: false)
const { run } = await trace("refund-agent", () => runAgent());
const { diff } = await fork(run, () => runAgent(), {
  fromStep: "read_policy",
  overrides: { read_policy: { output: { ceiling: 50 } } },
});
// diff.blockedWrites === 1, real Stripe refunds sent === 0
```

### Python (Zero Runtime Dependencies · `import vitryc`)

```python
import vitryc

# 1. One unified entry point with typed provider -> model narrowing
vitryc.instrument(client, provider="claude", model="claude-sonnet-4-6")
# Also: provider="openai" | "gemini" | "huggingface" | "qwen" — or auto-detect: vitryc.instrument(client)

sinks = vitryc.MultiSink([vitryc.JsonlSink("runs.jsonl"), vitryc.HttpLogSink(COLLECTOR_URL)])

# 2. Label read vs. write tool boundaries
@vitryc.tool(kind="retrieval", effect="read")
def fetch_policy(topic: str) -> dict:
    return {"ceiling_cents": 2000}

@vitryc.tool(kind="tool", effect="write")
def issue_refund(amount_cents: int) -> dict:
    return {"refunded": amount_cents}

# 3. Record locally, fork with writes fail-closed, isolate cause
store = vitryc.ExecutionStore(".vitryc/traces.sqlite3")
with vitryc.trace("refund-agent", store=store, on_event=sinks) as run:
    run.set_decision(run_agent())

fork = vitryc.fork_run(store, run.run.id, from_span="fetch_policy", overrides={"fetch_policy": {"output": {"ceiling_cents": 5000}}})
```

### Instant Local Studio & GraphiQL Explorer

```sh
vitryc dev            # Guided trace + Studio UI on http://127.0.0.1:8129
make up               # PostgreSQL 17 + Electric SQL + Studio at http://127.0.0.1:8129
make try              # Guided release-check demo in Docker (zero host venv)
```

Or check an independent evidence contradiction offline with no API keys:

```sh
vitryc review-claim examples/evidence/stock-question.json examples/evidence/stock-snapshot.json --trusted-local
```

---

## What Vitryc Bundles

| Layer | Capabilities |
| :--- | :--- |
| **01 / Frontier & Open-Weight SDKs** | Unified `instrument({ provider, model })` across **Claude**, **OpenAI**, **Gemini**, **HuggingFace**, **Qwen**, **Vercel AI SDK** (`vitrycMiddleware`), and **LangGraph**. Native SDK objects stay untouched. |
| **02 / Weights & Neural Lab** | Lower-level **weights, token-logit, and activation/residual interventions** inside `src/neural/` for open-weight checkpoints (Ollama, vLLM, SGLang, HuggingFace). |
| **03 / Event-Driven API & Logging** | **Pothos + GraphQL Yoga** TS server with **GraphQL Subscriptions over SSE** (zero polling), modern GraphiQL Explorer, embedded SDL docs, **Electric SQL** Postgres 17 sync, and out-of-the-box `JsonlSink` / `HttpLogSink`. |
| **04 / Surfaces, UI & CI/CD** | Local-first **Vitryc Studio** (React 19 + Vitro **shadcn** primitives + Lucide icons), **CLI**, **read-only MCP stdio server** for Claude Code / Cursor, and **GitHub Actions** plain-English PR checks with API-recallable JSON receipts. |

---

## Monorepo Architecture

Every package lives under `src/` with tests and formal verifiers colocated directly beside the modules they verify:

```text
vitryc/
├── src/
│   ├── engine/               # Zero-dep Python SDK (`import vitryc`) + stdio worker + colocated tests & verifiers
│   │   ├── integrations/     # Unified instrument() (Claude, OpenAI, Gemini, HF, Qwen), MCP, LangGraph, OTel, GHA
│   │   ├── sdk/              # Fork/Replay, Causal Bisect, Model Matrix, Differential, Receipts, Z3 & replay verifiers
│   │   ├── rules/            # 3-valued fail-closed policy kernel, bitemporal clocks & formal math verifiers
│   │   ├── observation/      # Independent evidence & Ed25519 corroboration
│   │   ├── journal/          # Crash-safe write-ahead journal & governance
│   │   ├── commands/         # CLI (`vitryc`)
│   │   └── worker.py         # Bounded JSON-RPC stdio worker for the TypeScript GraphQL server
│   ├── sdk/                  # Zero-dep TypeScript SDK (`@vitryc/sdk`): typed instrument(), Vercel AI middleware, fork/replay
│   ├── studio/               # Local-first DevTools + GraphQL Subscriptions (SSE) + Electric SQL + PG 17
│   │   ├── server/           # Pothos + GraphQL Yoga TS API + GraphiQL Explorer + tests
│   │   ├── api/              # Python Studio GraphQL API, Event Bus, Electric Proxy, SQLite/PG 17 stores
│   │   └── web/              # React 19 / TypeScript DevTools UI (Vitro shadcn primitives + Lucide) + tests
│   └── neural/               # Open-Weight Neural Lab: weights, token logits, activation/residual swaps + offline canvas
├── examples/
│   ├── domains/              # High-risk playbooks: clinical_triage, treasury_wire, cloud_deploy, contract_compliance
│   └── ci_dogfood.py         # GitHub Actions PR verification recorder & plain-English comment renderer
├── docs/                     # Brochure, Math-to-Logic Guide, Walkthrough Video & reference guides
└── release/                  # Reproducible zero-dep wheel & private evaluation kit builder
```

---

## Verification & Common Commands

```sh
make test             # Run colocated engine, neural, Studio API, and web tests in Docker
make demo             # Run Fork & Replay + offline domain workflows in Docker
make verify-math      # Run formal policy verification oracles
make verify-replay    # Audit Fork & Replay invariants + live Studio guardrails
make neural-lab       # Build standalone offline Neural Lab kit (dist/neural-lab/)
make review-pr        # Verify push & PR checks for HEAD in private Studio
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [docs/validation.md](docs/validation.md) for development, security, and validation boundaries.
