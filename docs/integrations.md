# Vitryc Integrations: Frontier Models, Open Weights, Sinks, MCP & CI

Vitryc sits **around your existing model clients and tools** with zero runtime dependencies and without altering native SDK return objects. Every model call, read tool, and guarded write tool feeds into the exact same trace, write-locked fork engine (`0 live writes`), and policy-aware audit pipeline.

---

## 1. Frontier Models & Open Weights (Python)

Use `vitryc.instrument(client, provider=..., model=...)` (or auto-detect via `vitryc.instrument(client)`). Supported typed providers: `openai`, `claude` / `anthropic`, `gemini` / `google`, `xai` / `grok`, `deepseek`, `huggingface`, `qwen`, and `open_weights` (Ollama, vLLM, SGLang, OpenRouter, Groq, Together, or any Python callable).

### OpenAI (`gpt-5.4`, `gpt-4.1`, `o4-mini` — Chat Completions & Responses API)

```python
from openai import OpenAI
import vitryc

client = vitryc.instrument(OpenAI(), provider="openai", model="gpt-5.4")

with vitryc.trace("wire-review", store=store) as sess:
    resp = client.responses.create(model="gpt-5.4", input="Review wire W-42")
    sess.set_decision(resp.output_text)
```

### Anthropic Claude (`claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-4-5`)

```python
from anthropic import Anthropic
import vitryc

client = vitryc.instrument(Anthropic(), provider="claude", model="claude-sonnet-4-6")

with vitryc.trace("release-gate", store=store) as sess:
    msg = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        messages=[{"role": "user", "content": "Check canary error rate"}],
    )
    sess.set_decision(msg.content[0].text)
```

### Google Gemini (`gemini-2.5-pro`, `gemini-2.5-flash` — `google-genai`)

```python
from google import genai
import vitryc

# Wraps client.models.generate_content and normalizes usage_metadata tokens
client = vitryc.instrument(genai.Client(), provider="gemini", model="gemini-2.5-pro")

with vitryc.trace("triage-agent", store=store) as sess:
    resp = client.models.generate_content(
        model="gemini-2.5-pro",
        contents="Decide whether refund R-109 meets the $50 limit.",
    )
    sess.set_decision(resp.text)
```

### xAI Grok (`grok-4`, `grok-3`, `grok-3-mini`)

```python
import os
from openai import OpenAI
import vitryc

# Auto-detects provider="xai" from base_url, or pass provider="grok" explicitly
grok = vitryc.instrument(
    OpenAI(api_key=os.environ["XAI_API_KEY"], base_url="https://api.x.ai/v1"),
    provider="grok",
    model="grok-4",
)

with vitryc.trace("incident-triage", store=store) as sess:
    resp = grok.chat.completions.create(
        model="grok-4",
        messages=[{"role": "user", "content": "Assess rollback risk for build-99"}],
    )
    sess.set_decision(resp.choices[0].message.content)
```

### DeepSeek, Qwen, Hugging Face & Self-Hosted Open Weights (Ollama, vLLM, SGLang, OpenRouter)

```python
import os
from huggingface_hub import InferenceClient
from openai import OpenAI
import vitryc

# DeepSeek (auto-detected from base_url)
deepseek = vitryc.instrument(
    OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com"),
    provider="deepseek",
    model="deepseek-reasoner",
)

# Hugging Face Inference Router (Allen AI OLMo-2, Llama 3.3, Qwen3, Mistral, DeepSeek-R1)
hf = vitryc.instrument(
    InferenceClient(token=os.environ["HF_TOKEN"]),
    provider="huggingface",
    model="allenai/OLMo-2-1124-13B-Instruct",
)

# Local Ollama / vLLM / SGLang / OpenRouter (any OpenAI-compatible server)
ollama = vitryc.instrument_open_weights(
    OpenAI(api_key="ollama", base_url="http://127.0.0.1:11434/v1"),
    model="qwen3:32b",
    name_prefix="ollama",
)
```

### Cross-Model Forking (Swap Models on the Exact Same Recorded Tool Reads)

Because read tools replay from the recorded cassette in `0 ms` and write tools stay fail-closed (`0 live writes`), you can compare how `gpt-5.4`, `claude-sonnet-4-6`, `gemini-2.5-pro`, or `grok-4` behave on the exact same production inputs:

```python
forked = vitryc.fork_run(
    store,
    original.run.id,
    from_span="openai.chat.completions",
    agent_fn=agent,
    overrides={"openai.chat.completions": {"model": "gpt-4.1"}},
)
diff = vitryc.compare_runs(original.run, forked)
```

---

## 2. TypeScript SDK (`@vitryc/sdk`) & Vercel AI SDK

`@vitryc/sdk` works with **any Vercel AI SDK provider** (`@ai-sdk/openai`, `@ai-sdk/anthropic`, `@ai-sdk/google`, `@ai-sdk/xai`, `@ai-sdk/deepseek`, `@ai-sdk/huggingface`) via `vitrycMiddleware()`, and with native vendor clients (`openai`, `@anthropic-ai/sdk`, `@google/genai`, `@huggingface/inference`) via `instrument()`:

```ts
import { generateText, wrapLanguageModel } from "ai";
import { google } from "@ai-sdk/google";
import { xai } from "@ai-sdk/xai";
import { policy, trace, vitrycMiddleware, wrap } from "@vitryc/sdk";

// Swap google("gemini-2.5-pro"), xai("grok-4"), openai("gpt-5.4"), or anthropic("claude-sonnet-4-6")
const geminiModel = wrapLanguageModel({
  model: google("gemini-2.5-pro"),
  middleware: vitrycMiddleware({ provider: "gemini", model: "gemini-2.5-pro" }),
});
const grokModel = wrapLanguageModel({
  model: xai("grok-4"),
  middleware: vitrycMiddleware({ provider: "xai", model: "grok-4" }),
});

const refundPolicy = policy({ amount_cents: { max: 50_000 } }).extend({ status: "delivered" });
const tools = wrap(rawTools, { read: ["get_*"], write: ["issue_*"], policy: refundPolicy, enforce: "block" });

const { run } = await trace("refund-agent", () =>
  generateText({ model: geminiModel, tools, prompt: "Process refund R-109" }),
);
```

For LangGraph / LangChain in Python, attach `vitryc.DevToolsLangChainRecorder(session)` as a callback handler.

---

## 3. Frontier APIs vs. Open-Weight Neural Lab

| Capability | Closed Frontier APIs (OpenAI, Claude, Gemini, Grok) | Open-Weight Models (HF, OLMo-2, Llama, Qwen, vLLM) |
| :--- | :--- | :--- |
| **Runtime Write Guards (`vitryc.wrap`)** | Full support (`block` / `deny` / `alert`) | Full support (`block` / `deny` / `alert`) |
| **Counterfactual Fork & Model Swaps (`0 live writes`)** | Full support | Full support |
| **Why & Audit (Phase Alignment, Stage 1→2, Walsh/Banzhaf Pairs, Ranked-Context, ToolRobustBench, Invariance)** | Full support (black-box counterfactuals) | Full support |
| **Neural Lab (Activation Patching, Layer×Token Heatmaps, Logit Steering)** | Not available (closed APIs hide weights/activations) | Full support in Studio Neural Lab (`Connect -> Open-Weight Models`) |

---

## 4. Non-Blocking Structured Log Sinks

Stream policy verdicts, blocked writes, and token-spin alerts to files or your observability stack without blocking agent latency:

```python
import os
import vitryc

sinks = vitryc.MultiSink([
    vitryc.SentryLogSink(dsn=os.environ["SENTRY_DSN"], environment="production", only_alerts=True),
    vitryc.OtlpLogSink("https://otel.internal/v1/logs", fail_open=True),
    vitryc.DatadogLogSink(api_key=os.environ["DD_API_KEY"], fail_open=True),
    vitryc.LangfuseSink(public_key="pk_...", secret_key="sk_...", fail_open=True),
    vitryc.JsonlSink(".vitryc/runs.jsonl"),
])

with vitryc.trace("refund-agent", store=store, on_event=sinks) as session:
    session.set_decision(run_agent())
```

---

## 5. Read-Only MCP Server & CLI for Coding Agents (GraphQL Cloud or Local DB)

Connect Claude Code, Cursor, Codex, or T3 Code to Vitryc over MCP stdio (`pip install 'vitryc[integrations]'`). Every MCP tool is strictly read-only (`readOnlyHint=True`, `openWorldHint=False`), and API keys / DB credentials are never echoed back to the model.

- **Always-on policy & coding-agent tools:** `list_starters`, `verify_example`, `verify_trace`, `verify_coding_delivery` (checks allowed file paths, approved base SHA, frozen test-suite SHAs, and irreversible failure gates), and `evaluate_policy_rules` (3-valued fail-closed policy evaluation).
- **Live execution & audit tools (unlocked via HTTPS GraphQL or `--db`):** `list_runs`, `inspect_run`, `diff_runs`, `suggest_fixes`, and `audit_run`.

```sh
# Option A (Recommended for Cloud Studio — keeps Postgres 17 100% private in VPC):
VITRYC_STUDIO_URL="https://studio.vitryc.app" \
VITRYC_API_KEY="vitryc_..." \
vitryc mcp --project default

# Option B (Direct local Docker Postgres 17 or SQLite store):
VITRYC_STUDIO_DSN="postgresql://vitryc:vitryc@127.0.0.1:5432/vitryc" vitryc mcp

# CLI: run a 0-write counterfactual audit on any recorded run (GraphQL or DB)
VITRYC_STUDIO_URL="https://studio.vitryc.app" VITRYC_API_KEY="vitryc_..." vitryc audit <RUN_ID>
```

---

## 6. GitHub Actions Dogfooding & API-Recallable PR Records

Vitryc verifies every pull request in `.github/workflows/verify.yml` via `examples/ci_dogfood.py`:
- Runs a safe replay with writes locked (`0` live writes), independent fact check, offline SHA-256 receipt verification, and 6/6 repeatability root-cause check.
- Posts/updates a single plain-English PR comment with a pass/fail summary table, collapsible step-by-step trace diff, 6/6 repeatability breakdown, commit history, and an embedded machine-readable `<!-- vitryc-ci-data: ... -->` JSON record recallable via the GitHub API:

```sh
gh api repos/vitro-dynamics/vitryc/issues/<PR_NUMBER>/comments | python -B -m examples.ci_dogfood recall
```
