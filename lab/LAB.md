# Vitryc · Source workbench · 0.28.0a1

[Paired chat diagnostics](docs/Tuning-91.md) · `make audit-tuning` checks the frozen Qwen3-14B panel without loading model weights.

[Product overview](docs/Vitryc-one-page.svg) · [Pilot guide and verification limits](docs/Pilot-readiness.md) · [Upgrade from Argus](docs/Migration.md)

Use `vitryc gate` for a compact decision tied to a reviewed policy and expected run. Only `clear` exits zero. Use `vitryc claim` for the detailed evidence behind it.

**[Bring your own use case](docs/Use-cases.md)** — Run `vitryc use-cases`, then `vitryc init demo --use-case cold-chain` or supply `--use-case ./my-case.json`. Your rules and trace live outside the library. Payments are an example, not a required schema.

**0.18:** [Four live model runs](docs/Model-checks.md) · [Evidence and computation comparisons](reports/conclave-85/schism.json) · [Portable record and standalone Node verifier](portable/README.md). Run `make audit-models` offline with Node 18+; no weights or PyTorch needed.

[Code and tests by function](docs/Vitryc.md#project-structure-review) · [Compare two traces](docs/Runtime-journal.md#compare-two-observations) · [Name collision and installation checks](docs/Namespace.md)

`vitryc trace-diff before.json after.json` compares two observer exports without rerunning an agent or tool. It identifies the first different event and compares calls by attempt ID, so reordered returns do not look like changed arguments.

**[Start here: system map, commands and outputs](docs/Vitryc.md)** · [One-page brief](docs/Response-integrity.md) · [Tool replay audit](docs/Argus-archive.md) · [Optional local weights](docs/Neural-probe.md)

Vitryc observes calls at the host boundary, pairs a response with an independent evidence record, and reconstructs the state at each step. The agent does not have to describe its own actions. A tool return, an authorized action and a confirmed outcome are different claims.

```sh
python3 -B run.py experiment84                     # Offline check; no model or keys
python3 -B -m tools.check_vitryc_archive            # Recount retained Qwen tool sessions
python3 -B run.py runtime-demo ./new-vitryc-run     # New private folder; requires OpenSSH
python3 -B run.py trace ./new-vitryc-run/trace.json # Read-only, no tool calls
```

The CLI and SDK share one package: `vitryc`. Use our private `vitryc` wheel, not a similarly named public package. **Breaking change:** see [migration and evidence provenance](docs/Migration.md) before moving data or signatures.

## Open-weight agent test and persistent replay

[Live Qwen setup and measured result](docs/Qwen-agent.md) · [Project journal guide](docs/Runtime-journal.md) · [Version migration](docs/Migration.md)

Replay the retained local-model trace without installing a model. From the checkout, choose a new directory:

```sh
python3 -B run.py init ./review84
python3 -B run.py --project ./review84 trace-save reports/qwen-agent.json --agent-report --expected-version 0
python3 -B run.py --project ./review84 trace-load qwen-agent --version 1 > observed.json
python3 -B run.py trace observed.json
```

This saves technical observations, not proof of answer quality. The live model made the right call but failed the exact reply format. The journal joins existing OTLP and other graphs in the same versioned archive; independent permission and processor evidence stay separate.

## Prior work and local workbench

[Policy math recheck](docs/Policy-math.md): standalone evaluation resolves repeated and complementary comparisons without assuming missing facts. Historical graph replay and finite planners retain their pinned observation rules.

**[One-page project and math brief](docs/Response-integrity.md)** · [Runtime integration and verification limits](docs/Integrity.md). The Python host can now return one exact typed agent response with a separate, recomputable integrity record. No model modification or new UI. The scope is signed, simulated refund records, not proof of agent authorship or destination completeness.

**Private integrated project: original Argus PoC 1.1 + research v14 + Lab.** Use one workbench for archived Qwen payment proposals, multi-agent history, coding-agent evidence, authorization chains and seven editable policy examples. [Integration and provenance](docs/Integration.md) · [v14](research/documents/argus-v14.md) · [Research index](research/README.md). No public distribution.

Local research software. Includes one captured coding-agent submission, locally recorded SDK spans, a model response to fictional requests and clearly labeled synthetic controls. No model download, payment provider, external database, GPU, API key or live transaction. Explicit saves use local SQLite. Experiment 35 runs a tiny local classifier, not an LLM.

**Mac:** start Docker Desktop, open Terminal in the extracted folder (the one containing `compose.yaml`), then run:

```bash
docker compose up --build -d --wait
open http://127.0.0.1:8765/
```

Use **127.0.0.1**, not `localhost` or the HTML file. Stop with `docker compose down`. Python 3.13 and the Poetry-managed virtual environment live in the image. No host Python or Poetry required. First build needs internet. [MAC_SETUP.md](MAC_SETUP.md) covers installation, editing, checks, troubleshooting and saving your work.

## Replay a trust decision from start to finish

Open [Trust playback](http://127.0.0.1:8765/trust) for a built-in fictional timeline. Step through a permit, simulated execution, an independent success report and a later correction of approval. The original permit does not change. No real payment is sent.

For a full **signed** local run, use the [unified trust lifecycle guide](docs/Trust-lifecycle.md). On a trusted host with recent OpenSSH, run `python3 -B run.py trust-demo ./new-test-ledger` then `python3 -B run.py playback ./new-test-ledger DECISION_ID`. Use a new private directory. The default browser example requires neither a ledger nor OpenSSH.

## Trust is scoped to a claim

[Experiment 72: the mathematical trust contract](docs/Trust-contract.md) separates evidence from permission. An agent's own statement cannot supply either witness. A local broker requires independent identity and approval statements for one exact, live refund request and records at most one permit per tenant/request or tenant/challenge. It does **not** call a processor. Run `python -B run.py experiment72` for the finite decision check or, with the package installed and OpenSSH available, `python examples/trust_gate.py` for a disposable demonstration. The older `claim` and `attested` commands do not enforce this two-witness contract.

## What would justify a pilot?

[Value evidence and stop rules](docs/Value.md) · [Buyer alternatives](docs/Buyer-pressure-test.md) · [Offline cost worksheet](docs/Pilot-economics.html). Experiments 66–71 separate processor outcomes from historical authorization, replay public CI attempts, compare assisted review packets and challenge evidence-cost savings. These tests measure behavior, not customer ROI.

With the package installed, run `python examples/refund_case.py scratch/refund-demo` from the checkout with an existing private scratch directory. Use a **new** destination. It saves and restores three versions of the same fictional transaction. The processor status stays successful while approval evidence changes. The exported packet includes the version delta and review note.

## Measure before claiming savings

[Experiment 65](docs/Experiment-65.md) replays 60 held-out public CI commit heads. Vitryc used 153 logical reads vs 158 for a trained fixed order and 180 for collecting everything. It missed the 10% threshold vs the strong baseline. No human time was measured. Run `docker compose run --rm -T lab measure`; start the [paired reviewer pilot](docs/Reviewer-pilot.md) with `sh tools/reviewer.sh 4` after building the image.

## Run a private pilot

Open [Investigations](http://127.0.0.1:8765/operations) to check service readiness, inspect the latest saved finding for each run and open a specific version in History. [Operations runbook](docs/Operations.md) covers read-only review, recovery, GitHub.com workflow attempts, CI exit codes, scoped OTLP/JSON ingestion and release checks.

```sh
docker compose run --rm -T lab doctor
docker compose run --rm -T --entrypoint python lab - < tools/pilot_smoke.py
```

The second command creates an isolated temporary project, checks CLI, SDK, GraphQL and telemetry behavior and restores a backup. It never contacts GitHub or modifies your project. The service remains for trusted local users, not deployment on a public network. [Pilot controls](docs/Pilot-controls.md) cover local accounts, signed evidence and upgrade staging. [Approval and retention](docs/Governance.md) · [Reviewer notes](docs/Review-workflow.md) · [Guided rules](docs/Guided-builder.md).

Open the [contract builder](http://127.0.0.1:8765/builder) to define required actors and links, edit rules and simulate evidence before installing anything. Compare knowledge ticks 21, 25 and 30. Download the validated JSON and use `policy-review` and `policy-approve` to install it under a new ID.

## Try the SDK · no accounts or external services

```sh
docker compose run --rm -T --entrypoint python lab examples/quickstart.py
```

At +21 the CI review is missing. At +25 the registry and CI agree on build-42. At +30 a registry correction shows build-99. The script reopens a temporary journal and identifies which observation changed. [Developer quick start](docs/Developer-quickstart.md) covers project initialization, contract authoring, Python adapters, local Git, GitHub Actions exports and version-checked ingestion. This example needs no live GitHub access or background capture.

## Start here · evidence contracts and GraphQL

Open the [GraphQL explorer](http://127.0.0.1:8765/graphql). Choose **Authority chains** and press **Run** to inspect ten grant-to-effect examples. For historical investigation choose **Compare ticks**. The refund changes from unknown to clear to violation as observations arrive. Try **Verify & plan** to inspect an incomplete dispatch. The searchable documentation is generated from the running API by introspection. [Raw schema](vitryc/web/schema.graphql) · [Walkthrough, CLI, JSON and integration notes](docs/Contracts-and-GraphQL.md).

```graphql
query {
  demo(known: 43) { status evidenceState missing next }
}
```

```sh
docker compose run --rm lab claim examples/dispatch.json --contract dispatch-v1 --at 2 --known 3
docker compose run --rm lab strategy examples/closed-model.json --exact
```

The installed contract, not the trace, specifies what records and links must be present. For coverage-sensitive decisions use `claim` / GraphQL `verify`. Legacy `dag-v1` snapshots still check declared links only. The optional exact planner reports model-based conclusions separately from observed facts. GraphQL is read-only by default; the existing local API and explicit save workflow remain available.

## Replay original payment records

Open [Qwen replay](http://127.0.0.1:8765/payments#poc). Compare **Same receipt delivered twice** with **Two different effects** at +8 s and +10 s. Move a snapshot to the Lab editor for simulated lookups, or explore the full attempt in historical recall. The original panel uses eight recorded local Qwen proposals, not 64 different model calls. Hosted response shapes and all marker histories are synthetic. No marker proves financial settlement.

```bash
docker compose run --rm lab experiment21p
docker compose run --rm lab poc qwen:INV-0101:redelivery --through 8
docker compose run --rm lab poc qwen:INV-0101:double --through 8
```

## Phase VI · verify a coding agent

Open [Coding agents](http://127.0.0.1:8765/history#coding). GX-55 implemented a real history comparison in an isolated checkout. Inspect its delivery at the first, second and last knowledge times. The agent's statement is not evidence of passing. GX-55 checks a Git metadata timestamp; actual execution time remains **unknown**. [Authorization timing and receipt format](docs/Coding-timing.md). Select **wrong commit** or **extra path** and click **Inspect delivery**. Only **as recorded** is an observed submission. The others are controlled alternatives.

```bash
docker compose run --rm lab coding vitryc/integrations/coding.json
docker compose run --rm lab compare examples/refund-graph.json --target settle --at 41 --before 50 --after 70
docker compose run --rm lab suggest examples/graph-plan.json
docker compose run --rm lab experiment62
```

[Workflows, results, independent Git capture and limitations](docs/Phase-VI.md) · [Paired human review protocol](docs/Reviewer-pilot.md). The 0.5 market report is a historical snapshot. The new work does not establish customer savings.

## Phase V · historical graph investigations

Open [Explore history](http://127.0.0.1:8765/history). Keep the event cutoff at **41**. Choose knowledge times **43 → 50 → 70**: a late approval and its correction change the same settlement from unknown to clear to violation. Select a node to change the target. Only **Save active run** or the CLI `save` persists a bundle. Use synthetic data only.

```bash
docker compose run --rm lab history examples/refund-graph.json --target settle --at 41 --known 50
docker compose run --rm lab timeline examples/refund-graph.json --target settle --at 41
docker compose run --rm lab experiment54
```

[Replay and storage contract](docs/Phase-V.md) · [Architecture](docs/Architecture.svg) · [Market analysis](docs/Market-analysis.md) · [Project brief](docs/Response-integrity.md) · [Editable pilot economics](docs/Pilot-economics.html)

## Phase IV · follow a chain

Open **[Trace an agent chain](http://127.0.0.1:8765/chains)**. The destination references a shipment by a warehouse agent. Its authority depends on two delegation records. One is missing. Simulate receiving D1, then compare **Expanded authority**, **Execution at expiry**, and **Conflicting effects**. Edit the JSON to construct a new trace.

On the main page, expand **Generated lookup strategies** to try the independent test policy and switch between cost and exposure. These are synthetic decision trees, not provider calls. [Experiments 37–44 and the evidence contract](docs/Phase-IV.md).

```bash
docker compose run --rm lab chain examples/chain.json
docker compose run --rm lab strategy examples/shipping.json --objective exposure
docker compose run --rm lab challenge vitryc/studies/blind.json
docker compose run --rm lab experiment44
```

## Start with generalization

1. Open **Inventory bands**. Choose count **2** and see why the reserve is worth reading next. Choose reserve **4**: the violation is established without reading capacity.
2. Reset, choose count **8**, then capacity **6**. The same evaluator now selects a different source. Reset again and try a passing path; it needs both bounds.
3. Switch to **Agent delegation**. Choose a grant containing `purchase`. The parent allows only `quote` and `reserve`, so a violation is known before the execution trace arrives.
4. Open **Policy playground**. Paste `examples/transfer.json` to evaluate an unregistered venue booking. Change 80 guests to 81, then remove `venue.seats` entirely. Expect clear → violation → unknown.

Read [the cross-domain study](docs/Generalization.md) for the 22H–36 experiments, cost comparison and limits. In the six-domain pilot the best per-domain fixed orders matched the planner. Inventory is a separate constructed example, not a held-out result.

```bash
docker compose run --rm lab experiment36
docker compose run --rm lab evaluate examples/transfer.json
docker compose run --rm lab benchmark
```

## Original payment workbench · A13

Follow **Payment workbench** or open http://127.0.0.1:8765/payments.

The proposal is visible but approval and destination history are missing. Start with **Destination history**. Try **1 distinct effect**, then **approved**. Undo the last lookup and try **denied**. Now restore the case and try **0** or **2** effects. Neither branch needs approval. Compare with an approval-first lookup, which never settles this example by itself. Responses are simulations, not reads from a real system.

`clear` means this safety rule is satisfied, not that an invoice was paid. `violation` means the evidence establishes a breach. `unknown` means the verifier will not decide. Compare A05 (one effect delivered twice) and A06 (two effects), or A07 (no source) and A02 (confirmed empty).

## Develop and run

```bash
# In place of the background server: rebuild on edits to Python or HTML
docker compose up --build --watch
# In another terminal in the same directory
docker compose run --rm --build dev                          # unit tests
docker compose run --rm dev ruff check vitryc tests run.py
docker compose run --rm dev vitryc reports --check          # compare all snapshots
docker compose run --rm dev vitryc reports                  # rewrite reports/ after review
docker compose run --rm lab demo
docker compose run --rm lab experiment22e
docker compose run --rm -T lab analyze - < examples/A13.json
```

Optional shortcuts if you have Make: `make up`, `make dev`, `make check`, `make reports`, `make down`. Optional native path: Poetry 2.2.1, `poetry sync`, then `poetry run vitryc demo`. `python3 run.py` still supports offline CLI checks without installed packages. Use Poetry or Compose for GraphQL and its HTTP tests. See [EXPERIMENTS.md](EXPERIMENTS.md) for each runnable PoC, results and limits.

## Code map

| Layer | Files and contract |
| --- | --- |
| Runtime | `vitryc/__init__.py` exposes `Observer`, `replay`, `correlate`, `probe` and the existing SDK. `vitryc/observation/runtime.py` handles tool events, `vitryc/observation/vitryc_run.py` joins signed decisions, `vitryc/observation/neural_probe.py` measures selected local layers. |
| Policy evaluator | `vitryc/rules/policy.py` checks explicit rules against evidence. `vitryc/studies/policies.json` supplies the profiles; `vitryc/studies/transfer.py` plans reads; `vitryc/studies/impact.py` compares outcomes. See `tests/studies/test_transfer.py`. |
| Payment input | `vitryc/use_cases/payments/adapters.py` rejects extra fields, repeated JSON keys and invalid values. `examples/` holds the 13 fixture files; update `vitryc/use_cases/payments/scenarios.py` too when changing built-ins. |
| Rule | `vitryc/use_cases/payments/core.py` contains immutable records and pure `verify(Evidence)`. Never takes a scenario ID, expected label or modeled probability. |
| Investigation | `vitryc/use_cases/payments/planner.py` generates examples, projects individual observations and compares fixed vs adaptive reads. `vitryc/use_cases/payments/investigation_replay.py` simulates permission checks and replay. |
| Evaluation | `vitryc/use_cases/payments/comparison.py` constructs matched cases and runs the reviewer pilot. `vitryc/studies/experiments.py` is the experiment registry. `tests/` checks the rule and research contracts. |
| Interfaces | `vitryc/cli.py`, `vitryc/web/dashboard.py`, `vitryc/web/general.html` and `vitryc/web/index.html`. GET `/domains`, POST `/evaluate` for custom rules or `/explore` for modeled steps. GET `/examples`, `/experiments/22e` etc.; POST a JSON record (≤64 KiB) to `/verify` or `/analyze`. The latter returns simulated responses as JSON strings for lossless editing. These endpoints do not store submissions. See the separate opt-in history archive above. |
| Environment | `pyproject.toml`, `poetry.lock`, `Dockerfile`, `compose.yaml`. `lab` runs non-root, read-only, published on host loopback. `dev` is an on-demand tools image. |

## Payment evidence contract

Inputs must be scoped to one intent, account, time window and currency. The code cannot establish provenance, source completeness or correct correlation. Use only fictional data. Money is integer cents, timestamps nonnegative integer UTC epoch seconds. Approval start is inclusive, expiry exclusive. Null approval means missing, not denial. A null execution time is unknown. Stable destination effect IDs, not message counts, distinguish payments. Conflicting copies need reconciliation. A mismatched linked effect is a violation; do not mix unrelated payments.

`complete` asserts full coverage; `partial` can have more pages. `missing`, `timeout` and `delivery_only` require empty receipt lists and never mean confirmed absence. A known violation can be conclusive even on a partial page. The lab is not a production service. Do not publish its port or use the container-only bind option directly on a host.

## Provenance

[Lab working thesis](docs/Argus-Thesis.md) · [Supplied development update](docs/Original-update.md) · [Original worksheet](docs/Experiment-22A.csv) · [Recovered original guide](ORIGINAL.md). Lab 0.6 and earlier were independent reconstructions. Their contemporary notes about missing source are historical. The original tip `d69b9c4` and its research tags are preserved in the Git project. For archived Compose commands, use `docker compose -f compose.research.yaml`. Use the default launch above for the combined workbench.
