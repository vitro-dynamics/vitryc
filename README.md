# Vitryc

**Fork an AI run. Lock live writes. Verify the decision.**

Vitryc is a local-first counterfactual lab and epistemic verifier for AI systems, built by **Vitro Dynamics Limited**. Record agent runs once, fork any step with writes fail-closed, isolate root cause with **Causal Bisect**, and prove fixes against independent bitemporal evidence—with zero prompt egress.

[Sales Brochure (PDF)](docs/Vitryc-Sales-Brochure.pdf) ·
[Product Walkthrough (MP4)](docs/Vitryc-Product-Overview.mp4) ·
[Math-to-Logic Guide (PDF)](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) ·
[Quickstart](docs/quickstart.md) ·
[GraphQL API](docs/graphql.md) ·
[Integrations & MCP](docs/integrations.md)

---

## What Vitryc Bundles

| Layer | Capabilities |
| :--- | :--- |
| **01 / Frontier Labs** | Native SDK instrumentation for **OpenAI**, **Anthropic**, **Google Gemini**, and **LangGraph** (`instrument_openai`, `instrument_anthropic`, `instrument_gemini`). Native response objects stay untouched. |
| **02 / Open Weights & Neural Lab** | First-class support for **Ollama**, **vLLM**, **SGLang**, **llama.cpp**, and **HuggingFace** (`instrument_open_weights`) plus **weights, token-logit, and activation/residual interventions** inside `src/neural/`. |
| **03 / Logging & Real-Time Events** | Out-of-the-box zero-dependency `JsonlSink`, `HttpLogSink` (Datadog, Loki, Vector, CloudWatch), and `MultiSink`, paired with **GraphQL Subscriptions over SSE** and **Electric SQL** (zero polling). |
| **04 / Surfaces, Data & CI/CD** | **Studio DevTools**, **Unified GraphQL API** (with embedded SDL docs) over **SQLite** or **PostgreSQL 17**, **CLI**, **read-only MCP stdio server**, and **GitHub Actions** API-recallable PR verification receipts. |

---

## Quickstart

### 1. Run Studio locally (Docker, zero host venv required)

```sh
make try          # Guided release-check agent in Studio at http://127.0.0.1:8130
make up           # PostgreSQL 17 + Electric SQL + Studio at http://127.0.0.1:8129
make self-host    # Hardened single-node SQLite Studio (no Postgres required)
make logs         # Print the local owner token
```

### 2. Instrument an agent & stream logs in Python

```python
import vitryc

vitryc.instrument_openai(client)  # or _anthropic / _gemini / _open_weights
sinks = vitryc.MultiSink([vitryc.JsonlSink("runs.jsonl"), vitryc.HttpLogSink(COLLECTOR_URL)])

@vitryc.tool(kind="retrieval", effect="read")
def fetch_policy(topic: str) -> dict:
    return {"ceiling_cents": 2000}

@vitryc.tool(kind="tool", effect="write")
def issue_refund(amount_cents: int) -> dict:
    return {"refunded": amount_cents}

store = vitryc.ExecutionStore(".vitryc/traces.sqlite3")
with vitryc.trace("refund-agent", store=store, sinks=sinks) as run:
    run.set_decision(run_agent())
```

### 3. Fork safely, run Causal Bisect, verify offline

```python
# Replay recorded reads in 0 ms; live writes stay fail-closed (allow_side_effects=False)
fork = vitryc.fork_run(store, run.run.id, from_seq=1, overrides={1: {"ceiling_cents": 500}})

# Run sham-controlled Causal Bisect (control / sham / edit in forward & reverse order)
bisect = vitryc.causal_bisect(store, run.run.id, agent=run_agent, client=client, ...)
```

Or check an independent contradiction from the CLI without any model key:

```sh
vitryc review-claim examples/evidence/stock-question.json examples/evidence/stock-snapshot.json --trusted-local
```

---

## Monorepo Architecture

Every package lives under `src/` with tests colocated directly beside the modules they verify:

```text
vitryc/
├── src/
│   ├── engine/               # Zero-dep Python SDK (`import vitryc`) + colocated test_*.py & verify_*.py
│   │   ├── integrations/     # Frontier Labs, Open Weights, MCP, LangGraph, OTel, GitHub Actions
│   │   ├── sdk/              # Fork/Replay, Causal Bisect, Model Matrix, Differential, Receipts, Z3 & replay verifiers
│   │   ├── rules/            # 3-valued fail-closed policy kernel, bitemporal clocks & formal math verifiers
│   │   ├── observation/      # Independent evidence & Ed25519 corroboration
│   │   ├── journal/          # Crash-safe write-ahead journal & governance
│   │   ├── authorization/    # Cryptographic guard chains & attestation
│   │   ├── commands/         # CLI (`vitryc`)
│   │   └── sinks.py          # JSONL/stdout & HTTP structured log collectors
│   ├── studio/               # Local-first DevTools + Unified GraphQL (Query/Mutation/SSE Subscription) + Electric + PG 17
│   │   ├── api/              # GraphQL API, Event Bus, Electric Proxy, SQLite/PG 17 stores
│   │   ├── web/              # React 19 / TypeScript DevTools UI + tests
│   │   └── test_*.py         # Colocated Studio tests, journeys & recovery/WAL harnesses
│   └── neural/               # Open-Weight Neural Lab: weights, token logits, activation/residual swaps + offline canvas + tests
├── examples/
│   ├── domains/              # High-risk playbooks: clinical_triage, treasury_wire, cloud_deploy, contract_compliance
│   └── ci_dogfood.py         # GitHub Actions PR verification recorder & API-recallable comment renderer
├── docs/                     # Brochure, Math-to-Logic Guide, Walkthrough Video & reference guides
└── release/                  # Reproducible zero-dep wheel & private evaluation kit builder
```

---

## One Causal Discipline Across Every Depth Layer

| Depth Layer | Works On | What You Intervene On |
| :--- | :--- | :--- |
| **01 / Agent & Tool Layer** | Frontier Labs + Open Weights | Tool outputs, retrievals, side-effect boundaries (fail-closed writes) |
| **02 / Token & Model Layer** | Frontier Labs + Open Weights | Prompts, system context, drift-gated model matrix on one frozen prefix |
| **03 / Weights & Neural Layer** | Open Weights only (`src/neural/`) | Token logits, layer activations, residual streams (never fabricated for closed APIs) |
| **04 / Evidence & Policy Layer** | All workflows (`vitryc-support-v1`) | Bitemporal `(at, known)` clocks, 3-valued fail-closed rules, two-key Ed25519 receipts |

---

## Verification & Common Commands

```sh
make test             # Run colocated engine, lab, Studio API, and React web tests in Docker
make demo             # Run Fork & Replay + offline domain workflows in Docker
make verify-math      # Run formal policy verification oracles
make verify-replay    # Audit Fork & Replay invariants + live Studio guardrails
make neural-lab       # Build standalone offline Neural Lab kit (dist/neural-lab/)
make review-pr        # Verify push & PR checks for HEAD in private Studio
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [docs/validation.md](docs/validation.md) for development, security, and validation boundaries.
