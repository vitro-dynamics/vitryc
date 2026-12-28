# Phase V · Execution graphs and historical recall

Vitryc 0.5.0 · Synthetic data only · 26 December 2026

## What is preserved

The independent lab retains the payment verifier, single authority-chain tracer, policy playground and saved-trace replay experiments. The supplied earlier project update described historical persistence and replay under a changed model configuration. The original application's database and implementation are not in this repository. No formal “4D” interface was recovered, and no phone conversation, model memory or historical run data was imported.

This release adds **two independent clocks** for a graph of calls, plus run identity and pinned policy/model context. That is a practical working interpretation of four coordinates, not four time axes. Run identity and model context are metadata. The recorded rules are used, but replay does not run the historical model. The new archive starts empty. It cannot reconstruct facts nobody recorded.

## Try it independently

Run `docker compose up --build -d --wait`. Open http://127.0.0.1:8765/history. Target `settle`, event time 41. Change only **Known through**:

| Known by | Finding | Why |
| --- | --- | --- |
| 43 | Unknown | The processor result references a submission. The review required by that submission has not arrived. |
| 50 | Clear | A review recorded as occurring at 20 now reports approval. All required observations in this slice pass. |
| 70 | Violation | A later version of that same review reports a denial. The record at knowledge time 50 is not overwritten. |

At knowledge time 70, set **Occurred through** to 39: the settlement at 40 is not present, so its finding is unknown. Change the target to `ledger` to inspect a different branch. The analytics tag is context, not a prerequisite. A failed contextual record does not make the whole refund fail. The full-file index and editor deliberately show the entire supplied bundle, including later versions. The projection endpoint omits later records; the UI is a research browser, not a blinding or access-control boundary.

```bash
# Existing independent chain-of-authority test, no provider or model calls
docker compose run --rm lab chain examples/chain.json
# Edit a copy of examples/refund-graph.json on your Mac, then pipe it in
docker compose run --rm -T lab history - --target settle --at 41 --known 50 < my-run.json
docker compose run --rm -T lab timeline - --target settle --at 41 < my-run.json
# Persist a full synthetic bundle and inspect or export it
docker compose run --rm lab save examples/refund-graph.json
docker compose run --rm lab runs
docker compose run --rm -T lab recall refund-104 1 > recalled.json
docker compose run --rm -T lab history - --target settle --at 41 --known 43 < recalled.json
```

Use `/chains` for event authority, `/history` for a graph of dependencies, `/payments` for payment identity, and `/` for generalized policies. They are distinct validators. A graph run does not automatically establish that an external identity, delegation or payment is genuine. To test your own **simulated** calls, edit the fixture, change the run ID, import the file, click **Apply JSON** and select a node. This release does not intercept live provider calls or parse raw OpenTelemetry exports.

## Architecture and evidence contract

See `docs/Architecture.svg` or the editable SVG. `vitryc/journal/history.py` validates the bundle and projects readings. `vitryc/rules/policy.py` evaluates the rule referenced by each event. `vitryc/journal/archive.py` retains versions; `vitryc/studies/phase5.py` contains the experimental controls. `vitryc/web/history.html` is served by the local Python dashboard. The graph evaluator does not make provider calls, issue refunds, or invoke the separate acquisition planner.

- **Run:** a unique `run`, engine `dag-v1`, a `model` string and `policies` indexed by revision ID. Each policy contains rules and fixed `known` values. Each observation supplies `id`, `agent`, `policy`, `at`, `seen`, `requires`, `links` and `facts`. Policy constants cannot be overridden. See `examples/refund-graph.json` for the precise format.
- **Time:** nonnegative integer ticks of a common clock. Occurrence `at` must not exceed observation `seen`. For `(T,K)`, include records with `at ≤ T` and `seen ≤ K`. Within each event ID use the greatest visible `seen`. Revisions are complete fact replacements, not patches. Only facts and observation time may change. Equal ID/observation-time duplicates, cycles in required edges and invalid documents are rejected rather than silently resolved. Full-file validation occurs before projection. These are supplied timestamps, not independently attested receipt times.
- **Scope:** follow the target's mandatory `requires` edges backward. A referenced missing node is a gap; its own ancestors are not inferred. `links` are informational. Local failure or an observed required parent occurring after its child is a violation. Visible failure on the required path dominates missing inputs. Otherwise missing or undecided required checks yield unknown. Otherwise clear. A clear result assumes declared dependencies are complete; omitting an edge at capture can change the answer.
- **Archive:** `save` or **Save active run** writes the entire bundle as a local SQLite version. Identical saves are idempotent. Updates must preserve the previous bundle and append observations whose `seen` is strictly later than the earlier watermark. Backdated evidence can have an earlier occurrence, not an earlier ingestion time. To change graph structure or pinned rules, use a different run ID. The host UTC save timestamp is distinct from the simulated clocks. The archive retains data and rules, not executable copies of the Python runtime; preserve this release for exact evaluator reproduction.
- **Persistence:** the `lab` service uses the project-scoped `history` volume mounted at `/history`. Ordinary restarts and `docker compose down` retain it. Removing the volume deletes it. A new Compose project name or directory may select a new volume. Export important runs first. Native CLI default: `scratch/history.sqlite3`; override with `VITRYC_DB`. The `dev` service is for tests, not shared storage. No automatic migration from previous packages.
- **Limits:** plaintext, local, no user accounts, encryption, retention enforcement, source authentication or tamper resistance. The archive API offers no edit/delete operation, but the machine owner can change the database. Synthetic data only. 256 event versions, 32 policy IDs, 64 KiB per submitted HTTP body and per compact saved document. Large documents may need minification. Graph drawing is capped at 40 nodes; the table remains available.

## Experiment ledger

Run `docker compose run --rm lab experiment45` through `experiment54`. Reports are repeatable JSON; each row names its snapshot. Tests are in `tests/journal/test_history.py`.

| Experiment | Actual demonstration | Boundary |
| --- | --- | --- |
| 45 · graph | `graph-45.json`: two prerequisites converge on submission, which feeds two downstream records. | One run, declared IDs. |
| 46 · dependency | `dependencies-46.json`: making a contextual failure mandatory changes the finding. | Sensitivity to the edge definition, not causal attribution. |
| 47 · departure | `departure-47.json`: earliest observed violation occurred at 20, first became visible at 70. | Earliest recorded failure, not necessarily the true origin. |
| 48 · downstream | `downstream-48.json`: submit, settle and notify are reachable from the failed review. | Potential exposure, not proven damage. |
| 49 · missing | `late-records-49.json`: three point-in-time projections of the same settlement. | No invented intermediate evidence. |
| 50 · alternatives | `completions-50.json`: a missing gate admits two opposite hypothetical completions. | A synthetic branch is not an original record. |
| 51 · intervention | `interventions-51.json`: among three candidate blocks, withholding submission alone suppresses both modeled outputs. | Assumes every required predecessor gates execution; no retries, alternative path or real intervention. |
| 52 · scale | `graph-reads-52.json`: targeted predecessor traversal reads five distinct nodes versus up to 71 visible nodes. | Excludes building the index. Not measured provider or CPU savings. |
| 53 · ordering | `ordering-53.json`: 24 delivery permutations give the same two tied earliest failures. | Not a concurrency load test or distributed-clock guarantee. |
| 54 · transfer | `independent-54.json`: ten synthetic components generate 12 scenarios with separate expected labels. Five clear, four violation and three unknown; all matched. | Separate model-authored fixture from a supplied schema and verdict specification, not independent human validation or production agents. |

**Next engineering test:** require a stable transaction ID in a trace export and an independently supplied processor record. Exercise duplicate delivery, late corrections, permission refusal, missing coverage and ambiguous joins. Compare the reconstructed case packet against the same records in a conventional indexed query and review checklist. Do not claim the graph inferred cause.
