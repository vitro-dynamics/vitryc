# Vitryc

**Developer Tools for AI Agents.**

**Inspect. Replay. Intervene. Compare. Verify.**

Vitryc is a standalone, local-first debugging and verification workspace by Vitro Dynamics Limited. Capture full agent executions locally, inspect every step, **fork from any node** with deterministic upstream cassette replay and write-tool side-effect guardrails, compare original vs. experimental runs side by side, and verify claims against bitemporal external evidence.

---

## Quickstart (Docker-First Local Python + Electric Sync)

All local Python execution, Vitryc Studio, Postgres 16, and [electric.ax](https://electric.ax/) run inside native multi-arch Docker containers (Apple Silicon `arm64` + `x86_64`) — no host Python venv required.

```sh
make up           # starts Postgres 16 + Electric Sync + Vitryc Studio on http://127.0.0.1:8129
make logs         # shows the local owner token printed by Studio
make test         # runs all Python engine, Studio API, and React web tests inside Docker
make demo         # runs Fork & Replay and offline verification demos inside Docker
make shell        # opens a shell inside the containerized Python dev environment
make py CMD="-m vitryc.commands.cli --help"
```

Prefer zero-Postgres SQLite mode inside Docker? Run `make studio-sqlite`.

- **DevTools UI:** Open Studio → **DevTools** to inspect full execution payloads, fork from any step with deterministic cassette replay + write-tool guardrails, compare Original vs. Fork side by side, and view **Embedded GraphQL Schema Docs** (`GET /api/projects/{id}/graphql/schema`, `POST /api/projects/{id}/graphql`).
- **[Neural Lab](lab/neural/README.md) · research preview:** Open **Studio → Neural Lab**. Swap a channel in the guided simulation, then choose **Explore in Canvas → Compare another window → Run graph**. Compare held-out pairs and controls, not just the answer that flipped. The browser experiment is synthetic and never reads Studio traces or calls a provider.

  For an offline copy, run `make neural-lab` and open `dist/neural-lab/Neural.html`. For real checkpoint experiments extract `Vitryc-Neural-Lab.zip` from that directory, follow its README to install the optional dependencies and run `python3 start.py --checkpoint mini=/absolute/path/to/SmolLM2-135M-Instruct`. This is local research on supported open weights, not a production gate or an explanation of a closed model’s internals.
- **Developer Validation Protocol:** See [docs/validation.md](docs/validation.md).

### Capture, Fork & Replay in Python

```python
import vitryc

store = vitryc.start(".vitryc/traces.sqlite3")

@vitryc.tool(kind="tool", effect="read")
def db_lookup(order_id: str) -> dict:
    return {"order_id": order_id, "paid_cents": 4200}

@vitryc.tool(kind="retrieval", effect="read")
def retrieve_policy(topic: str) -> dict:
    return {"policy": "reject all refunds above 2000 cents"}

@vitryc.tool(kind="model", effect="read")
def model_decide(context: dict, model: str = "model-a") -> dict:
    allow = "5000" in context["policy"]
    return {
        "decision": "approved" if allow else "rejected",
        "usage": {"input_tokens": 3810 if allow else 4280, "output_tokens": 30},
    }

def run_agent() -> str:
    order = db_lookup("S17")
    doc = retrieve_policy("refunds")
    return model_decide(context={**order, **doc}, model="model-a")["decision"]

with vitryc.trace("refund-agent", store=store) as orig:
    orig.set_decision(run_agent())

# Fork at retrieve_policy: db_lookup is replayed from cassette (0 ms, never re-called),
# and any effect="write" tools are blocked by default unless explicitly allowed.
forked = vitryc.fork_run(
    store,
    orig.run.id,
    from_span="retrieve_policy",
    agent_fn=run_agent,
    overrides={"retrieve_policy": {"output": {"policy": "approve refunds up to 5000 cents"}}},
)

diff = vitryc.compare_runs(orig.run, forked)
print(diff["summary"])
```

---

## Real-Time Sync with [electric.ax](https://electric.ax/) (Option A Local Dev Stack)

Vitryc uses **Electric** (`electric.ax`) for real-time sync and live execution streaming:

- **Postgres 16 + Electric Sync (Shapes):** Reactive real-time sync of `vitryc_sync.runs`, `vitryc_sync.spans`, and `studio_sync.revisions` behind Studio's authenticated project-scoped proxy (`/api/projects/{id}/shapes/{table}`).
- **Durable Streams:** Append-only, offset-resumable HTTP streaming (`vitryc.DurableStreamClient`) for live agent runs and forked replays.
- **Standalone Fallback:** Zero-Docker local SQLite (`vitryc.ExecutionStore`) works out of the box when Postgres/Electric are not running.

Start the native multi-arch (Apple Silicon + x86_64) Postgres 16 + Electric stack:

```sh
make up
export VITRYC_STUDIO_DSN="postgresql://vitryc:vitryc@127.0.0.1:54329/vitryc"
export VITRYC_ELECTRIC_URL="http://127.0.0.1:3000"
```

---

## Repository Structure

```text
src/
  engine/       Core execution capture, Fork & Replay, Durable Streams, bitemporal evidence engine, CLI
  studio/       Local Studio API, Electric Shape proxy, Postgres migrations, React/TS DevTools client
tests/
  engine/       SDK, Fork & Replay, journal, bitemporal rules, integrations
  studio/       API, Electric proxy, storage, web DOM tests
examples/       Workflows, evidence adapters, LangGraph & capture examples
docs/           Configuration, integrations (MCP, LangChain, GraphQL, Actions), pilot guide
lab/            Slimmed research workspace (consolidated findings, formal verification math, optional neural lab)
release/        Reproducible zero-dependency wheel builder and manifests
```

See [lab/INDEX.md](lab/INDEX.md) and [lab/FINDINGS.md](lab/FINDINGS.md) for consolidated formal verification checks and historical research lessons.

---

Private Vitro Dynamics Limited repository.
