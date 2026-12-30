# Vitryc Integrations: Providers, Sinks, MCP & CI

## 1. Frontier Labs & Open Weights

Native SDK return objects stay completely untouched while every call is recorded immutably:

```python
import vitryc

# Frontier Labs
vitryc.instrument_openai(openai_client)
vitryc.instrument_anthropic(anthropic_client)
vitryc.instrument_gemini(gemini_client)      # alias: instrument_google

# Open Weights (Ollama, vLLM, SGLang, llama.cpp, HuggingFace callables)
vitryc.instrument_open_weights(local_client)
```

For LangGraph / LangChain workflows, attach `vitryc.DevToolsLangChainRecorder()` as a callback handler.

---

## 2. Out-of-the-Box Structured Log Sinks

Stream span and run events directly to files, stdout, or HTTP collectors (Datadog, Grafana Loki, Vector, CloudWatch) with zero extra dependencies:

```python
sinks = vitryc.MultiSink([
    vitryc.JsonlSink(".vitryc/runs.jsonl"),
    vitryc.HttpLogSink("https://collector.internal/ingest", headers={"Authorization": "Bearer ..."}),
])

with vitryc.trace("refund-agent", store=store, sinks=sinks) as session:
    session.set_decision(run_agent())
```

---

## 3. Read-Only MCP Server for Coding Agents

Connect Claude Code, Cursor, or Codex to Vitryc over MCP stdio (`pip install 'vitryc[integrations]'`):

```sh
# Policy & bitemporal verification tools only (list_starters, verify_example, verify_trace)
vitryc mcp --config vitryc.json

# Unlock local execution inspection (list_runs, inspect_run, diff_runs)
vitryc mcp --db .vitryc/dev-traces.sqlite3
```

Every MCP tool is strictly read-only (`readOnlyHint=True`, `openWorldHint=False`).

---

## 4. GitHub Actions Dogfooding & API-Recallable PR Records

Vitryc verifies every pull request in `.github/workflows/verify.yml` via `examples/ci_dogfood.py`:
- Runs a guarded fork (asserting `0` live writes), bitemporal differential check, offline SHA-256 receipt verification, and Causal Bisect.
- Posts/updates a single idempotent PR comment containing a **Mermaid execution-fork diagram**, verification gate table, commit history, and an embedded machine-readable `<!-- vitryc-ci-data: ... -->` JSON record.

Recall structured records for any PR directly from GitHub's API:

```sh
gh api repos/vitro-dynamics/vitryc/issues/<PR_NUMBER>/comments | python -B -m examples.ci_dogfood recall
```
