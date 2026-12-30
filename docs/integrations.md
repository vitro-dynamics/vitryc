# Vitryc Integrations: Providers, Sinks, MCP & CI

## 1. Frontier Labs & Open Weights

Pick a provider (`claude`, `openai`, `gemini`, `huggingface`, `qwen`) to get strict model autocomplete while native SDK return objects stay completely untouched:

```python
import vitryc

# Unified provider-typed entry point (or auto-detect: vitryc.instrument(client))
vitryc.instrument(claude_client, provider="claude", model="claude-sonnet-4-6")
vitryc.instrument(openai_client, provider="openai", model="gpt-5.4")
vitryc.instrument(gemini_client, provider="gemini", model="gemini-2.5-pro")
vitryc.instrument(hf_client, provider="huggingface", model="meta-llama/Llama-3.3-70B-Instruct")
vitryc.instrument(qwen_client, provider="qwen", model="qwen3-32b")
```

For TypeScript + Vercel AI SDK apps, use `@vitryc/sdk` (`instrument({ provider, model, client })` or `vitrycMiddleware()` with `wrapLanguageModel`). For LangGraph / LangChain workflows, attach `vitryc.DevToolsLangChainRecorder()` as a callback handler.

---

## 2. Out-of-the-Box Structured Log Sinks

Stream span and run events directly to files, stdout, or HTTP collectors (Datadog, Grafana Loki, Vector, CloudWatch) with zero extra dependencies:

```python
sinks = vitryc.MultiSink([
    vitryc.JsonlSink(".vitryc/runs.jsonl"),
    vitryc.HttpLogSink("https://collector.internal/ingest", headers={"Authorization": "Bearer ..."}),
])

with vitryc.trace("refund-agent", store=store, on_event=sinks) as session:
    session.set_decision(run_agent())
```

---

## 3. Read-Only MCP Server for Coding Agents

Connect Claude Code, Cursor, Codex, or T3 Code to Vitryc over MCP stdio (`pip install 'vitryc[integrations]'`):

```sh
# Policy & bitemporal verification tools only (list_starters, verify_example, verify_trace)
vitryc mcp --config vitryc.json

# Unlock PostgreSQL 17 execution inspection (list_runs, inspect_run, diff_runs, suggest_fixes)
VITRYC_STUDIO_DSN="postgresql://user:pass@host:5432/vitryc?sslmode=require" vitryc mcp

# Or pass --db explicitly (Postgres 17 DSN or local file)
vitryc mcp --db "postgresql://vitryc:vitryc@127.0.0.1:5432/vitryc"
```

Every MCP tool is strictly read-only (`readOnlyHint=True`, `openWorldHint=False`), and database credentials are always stripped before returning metadata to the model.

---

## 4. GitHub Actions Dogfooding & API-Recallable PR Records

Vitryc verifies every pull request in `.github/workflows/verify.yml` via `examples/ci_dogfood.py`:
- Runs a safe replay with writes locked (`0` live writes), independent fact check, offline SHA-256 receipt verification, and 6/6 repeatability root-cause check.
- Posts/updates a single plain-English PR comment with a pass/fail summary table, collapsible step-by-step trace diff, 6/6 repeatability breakdown, commit history, and an embedded machine-readable `<!-- vitryc-ci-data: ... -->` JSON record recallable via the GitHub API.

Recall structured records for any PR directly from GitHub's API:

```sh
gh api repos/vitro-dynamics/vitryc/issues/<PR_NUMBER>/comments | python -B -m examples.ci_dogfood recall
```
