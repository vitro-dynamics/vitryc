# Vitryc

**Fork an AI agent’s execution. Change one input. See what changes downstream.**

Record model and tool calls with the Python SDK. In Studio, pick a step, replay
the recorded prefix and run a new branch with a registered agent. Compare the
decisions and check both against evidence you control. Without a runner, Studio
shows a simulation and leaves uncomputed steps unknown. The original stays intact.

Start with `make try` for an editable agent, or [choose a deployment](docs/platform.md)
for private Studio, the SDK, a local chat model or open-weight Neural Lab.
CI is one example of a claim you can check, not a prerequisite.

[Two-page pilot brief](docs/Vitryc-Sales-Brochure.pdf) ·
[Technical reference](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) ·
[Internal validation](docs/ci-validation.md) · [Self-host](docs/self-host.md)

**Try a contradiction** with an installed SDK in this checkout. No model or provider key:

```sh
vitryc review-claim examples/evidence/stock-question.json examples/evidence/stock-snapshot.json --trusted-local
```

The agent said `enough` for an order of 10. The independent record shows 8. The
record is eligible but the answer is contradicted (exit 1). Vitryc keeps the proposal,
reports the reference `short` and withholds the verdict. It does not place an order.
[Use signed sources and recheck receipts](docs/claim-review.md) · [Product status](docs/readiness.md)

**Investigate a decision in Studio.** [Record six local workflows](docs/outcome-review.md)
with a scripted agent or a local chat checkpoint. Select a run to inspect its
inputs, compare the proposed answer with the actual test exit code, restored file
or ledger balance, and download a checked receipt. The [release exercise](#debug-a-bad-release-recommendation)
adds controlled edits. [Rehearse recovery](docs/recovery-drill.md) on disposable data.

**Use Vitryc on Vitryc:** [reproduce a Studio backup failure](docs/dogfood.md),
compare all 12 outcomes with SQL, and verify whether the fix survives a repeat
and reversion. [Require two signed sources](docs/claim-review.md#require-two-signed-sources)
when one source is insufficient.

Run **`make try`** to investigate a broken release agent in Studio.
[Experiment guide and GraphQL API](docs/experiments.md) · [Neural Lab](lab/neural/README.md)

---

## Private self-hosting

From an authorized checkout, run `make self-host` and then `make self-host-token`
in a private terminal. Open `http://127.0.0.1:8129`. This starts an empty,
persistent SQLite Studio without a Vitryc account or cloud service. [Review a real
CI run, restart or use an SSH tunnel](docs/self-host.md). This private alpha is
not yet licensed for public redistribution.

Run `make pilot-example` with the private instance running. In **DevTools**, refresh
and open the fictional CI pair. The push succeeded but the pull request failed.
No GitHub login is needed for this exercise. For our own repository,
[`make review-pr`](docs/ci-validation.md) checks both runs for the exact local commit.

## Development quickstart (Docker, Python and Electric Sync)

All local Python execution, Vitryc Studio, Postgres 16, and [electric.ax](https://electric.ax/) run inside native multi-arch Docker containers (Apple Silicon `arm64` + `x86_64`) — no host Python venv required.

```sh
make try          # editable release agent in Docker at http://127.0.0.1:8130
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

## Debug a bad release recommendation

Run **`make try`** from a trusted checkout with Docker Compose. No host Python or Node installation is required.
The host edits the agent; Docker runs it with a dedicated Postgres review project and Electric
shape proxy. Executions remain in SQLite on the Studio volume, not a replicated trace stream.
Use the URL and private token printed in the terminal. Open **DevTools**.
A local agent recommended promoting a build that doesn’t match the approved release.
No API keys, provider calls or live writes. The scenario is synthetic; the Python
source, re-executions and evidence check are real.
1. On **release-check**, leave event time at 20. Move **Known by** from 21
   to 25 to 30. The same decision goes from **unknown** to **supported**
   to **contradicted**. The correction changed the evidence, not the recording.
2. At 30, select **Run 6 trials**. Test the corrected build against an unchanged
   control and a same-value sham in both orders. Inspect the two edit rows:
   the agent now holds the release and adds a review call.
3. **Export receipt**. Keep the detached pin separately. **Verify receipt**
   recomputes the finding without an agent call. The receipt does not attest
   that the recorded executions really happened.
4. Try **Model matrix** with both fixture alternatives. Compare their decisions,
   support and paths against each round's control. A request for review is
   neither a positive nor negative verdict, so its support is unknown.
5. Follow an **edit** trace. Change `history[0]` to `history[-1]` in the
   editable file printed at startup. **Recheck current agent** should now hold
   without the override. Undo it and recheck to see the failure return.

Each launch creates a fresh directory under `.vitryc/` and keeps your edits.
The check compares the recommendation with separate CI and registry observations,
not the output you replaced. It cannot establish whether the source records are true.

## Optional native fallback • `make try-native`

With Python 3.12 (including venv), Node 24 and npm, run `make setup` from the
repository root. It builds the web app and installs Studio into `.venv`.
Run `.venv/bin/vitryc studio` and use the private owner token printed in your
terminal. No Docker or model key required. An SDK-only install is not Studio.

### Capture, Fork & Replay in Python

```python
# my_agent.py: a separate module, because a fork imports the agent into its own process
import vitryc

@vitryc.tool(kind="tool", effect="read")
def db_lookup(order_id: str) -> dict:
    return {"order_id": order_id, "paid_cents": 4200}

@vitryc.tool(kind="retrieval", effect="read")
def retrieve_policy(topic: str) -> dict:
    return {"ceiling_cents": 2000}

@vitryc.tool(kind="model", effect="read")
def model_decide(context: dict, model: str = "model-a") -> dict:
    # Deterministic fixture, not a real model.
    allow = context["paid_cents"] <= context["ceiling_cents"]
    return {
        "decision": "approved" if allow else "rejected",
        "usage": {"input_tokens": 3810 if allow else 4280, "output_tokens": 30},
    }

def run_agent() -> str:
    order = db_lookup("S17")
    doc = retrieve_policy("refunds")
    return model_decide(context={**order, **doc}, model="model-a")["decision"]
```

```python
# debug.py
import vitryc
from my_agent import run_agent

store = vitryc.start(".vitryc/traces.sqlite3")

with vitryc.trace("refund-agent", store=store) as orig:
    orig.set_decision(run_agent())

# Fork at retrieve_policy: db_lookup is replayed from cassette (0 ms, never re-called),
# and any @vitryc.tool not labelled effect="read" is blocked. Code that isn't wrapped as a
# tool can still write. docs/validation.md lists exactly what is and isn't covered.
forked = vitryc.fork_run(
    store,
    orig.run.id,
    from_span="retrieve_policy",
    agent_fn=run_agent,
    overrides={"retrieve_policy": {"output": {"ceiling_cents": 5000}}},
)

diff = vitryc.compare_runs(orig.run, forked)
print(diff["summary"])
```

### Reopen a local agent

Save the two snippets as `my_agent.py` and `debug.py` in a trusted directory.
Activate the setup environment (`. .venv/bin/activate` from the checkout) first.
From the directory with the snippets:

```sh
python debug.py
vitryc studio --db .vitryc/traces.sqlite3 --runner refund-agent=my_agent:run_agent
```

In DevTools, select the recorded `refund-agent`, fork `retrieve_policy` and
replace its output with `{"ceiling_cents":5000}`. Expect a replayed lookup and
a recomputed approval. That change alone is **not** evidence of correctness.
Without a matching runner you get a simulation, not a new decision.

For your own agent, use its recorded name and a synchronous, zero-argument
function in a local Python file. Only use your own isolated, sanitized test
module and database, with no real credentials. The function and module-level
code run on each fork in a guarded process. Live-write opt-in is disabled for
this runner. [The guard is not a sandbox](docs/validation.md); unwrapped code
can still act. Without Postgres, the profile and reviews are temporary. With
`VITRYC_STUDIO_DSN`, an isolated owner-only runner profile persists under
the Studio home and can use `VITRYC_ELECTRIC_URL`. The Docker runner binds
inside its container and publishes only to host loopback. Keep the token and
execution database private.

---

## Storage and optional Electric Sync

`make up` starts Studio, PostgreSQL 16 and Electric. PostgreSQL stores Studio
projects, reviews and revision counters. The web client polls Studio for a
project revision. With a PostgreSQL profile and `VITRYC_ELECTRIC_URL`, Studio
requests a project-scoped Electric Shape snapshot of `studio_sync.revisions`
and falls back to a SQL read on failure. This is a refresh hint, not a decision
input. “Electric configured” indicates configuration, not replication health.

Execution runs and spans live in **SQLite**, including Docker. The authenticated
Shape proxy (`/api/projects/{id}/shapes/{table}`) can expose published tables,
but this application does not mirror SQLite traces into the Postgres runs/spans
tables. The UI does not subscribe to a live trace stream. `DurableStreamClient`
is a separate HTTP client. Standalone SQLite Studio is an explicit alternative,
not automatic database failover.

---

## Controlled experiments

[Compare a decision with independent evidence](docs/experiments.md) before and after a single replay edit. Try `python -m examples.differential` from an editable checkout. No API key required.

For a claim that requires **one** record, keep the raw proposal and withhold a verdict if the host cannot supply that record for the requested subject:

```python
from vitryc.observation.binding import mask_missing

proposal = "unequal"
verdict = mask_missing(proposal, subject="ticket-7", evidence_id=None, available=False)
assert verdict == "unknown"
```

Pass identity and availability from a trusted lookup, not from model output. This opt-in check never certifies a visible record or authorizes an action. Use the policy evaluator for compound claims. The [missing-evidence experiment](lab/neural/README.md#missing-evidence-without-prompt-tuning) compares this rule against model decisions and activation edits.

A cached prompt can stay identical after the required record expires or is revoked. Use `bind_decision` for a **single versioned record**. Select the expected reference independently of the lookup and pass the status of the actual record used. Each source ID should include its namespace or tenant.

```python
from vitryc.observation.binding import RecordRef, RecordStatus, bind_decision

expected = RecordRef("team-a/registry", "build-7", "revision-3")
# The host learned at time 22 that revocation took effect at 18.
status = RecordStatus(expected, valid_from=10, valid_until=30, seen=12, revocation=(18, 22))
result = bind_decision("promote", expected=expected, observed=status, at=20, known=25)
assert (result.proposal, result.verdict, result.reason) == ("promote", "unknown", "revoked")
```

The validity window is `[valid_from, valid_until)`. `at` selects the event; `known` limits what could have been seen. `known=21` reproduces the earlier eligible finding, not permission to act. Pass `observed=None` when trustworthy, complete status is unavailable. `revocation=None` means the trusted source reports no revocation. This helper does not fetch records, validate signatures, or intercept actions. See the [boundary pilot](lab/neural/README.md#observation-boundary).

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
