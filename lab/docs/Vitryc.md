# Vitryc 0.27 RC2 · System map and operating guide

**Start with one question:** did the tool return, and what independent evidence supports the agent's claim? Vitryc answers those separately. A successful callback is not a payment receipt. A matching weight fingerprint is not permission. This is a local engineering prototype, not a live payment integration.

## First run: no service, model or API key

Extract the source ZIP once. Run these commands from the folder containing `run.py`, using Python 3.9+ (3.13 recommended). The first two checks use the standard library. The signed example needs a recent `ssh-keygen` with `-Y` support. Use a **new** directory for each run.

```sh
python3 -B run.py experiment84
python3 -B -m tools.check_vitryc_archive
umask 077
python3 -B run.py runtime-demo ./case84 > case84-summary.json
python3 -B run.py trace case84/trace.json --step 1
python3 -B run.py trace case84/trace.json
```

At the first step `attempt-1` is pending. The complete trace has one normal callback return and no open attempts. The summary shows `unknown → established → refuted`. This is intentional: one identical reply is first missing a processor report, then supported, then contradicted by corrected approval. The simulation uses three disposable test keys on one machine. It does not move funds. No model generates the reply.

| File | What you get |
| --- | --- |
| `case84-summary.json` | Run/decision ID, attempt ID, trace checkpoint and results. Retain a trusted copy separately. |
| `case84/request.json`, `response.json` | Exact fictional request and exact response bytes. Do not reformat the response. |
| `case84/trace.json` | Ordered event metadata, identifiers and digests. No tool arguments, raw result, model tensors or exception strings. |
| `case84/ledger/guard.sqlite3` | Local decision and execution journal, including signed witnesses and observations. Not covered by general project backups. |
| `case84/report-{2,3,4}.json` | Matched attempt, observed tool state and the response/claim pair at each **ledger** step, not runtime event numbers. |
| `neural.json` (optional run only) | Selected parameter and activation summaries, retained separately. |

To recheck the current claim using separately selected input and the trace checkpoint:

```sh
id=$(python3 -c 'import json;print(json.load(open("case84-summary.json"))["decision_id"])')
head=$(python3 -c 'import json;print(json.load(open("case84-summary.json"))["trace_checkpoint"])')
python3 -B run.py correlate case84/ledger "$id" case84/response.json case84/trace.json --checkpoint "$head" --call-id attempt-1
```

`correlate` returns 0 established, **1 refuted (expected here)**, 2 invalid input or mismatch, 3 unknown. It verifies the trace and exact response, checks the selected call's full request and response digest against the simulated ledger execution, then uses the current signed evidence. A historical response cannot substitute for a current permit. `trace` only checks bookkeeping and returns 0 on a valid history even if calls failed or remain pending. Neither command executes a tool. See [historical claim replay](Integrity.md) for explicit ledger cutoffs.

## One project journal

Save a runtime trace with `python3 -B run.py --project PROJECT trace-save case84/trace.json --expected-version 0`. Use [the runtime journal guide](Runtime-journal.md) for checkpoint validation, restoration and version checks. The [open-weight Qwen run](Qwen-agent.md) includes a real, locally generated tool selection, a read-only host callback and a strict answer-grade failure. The signed example above remains a different, scripted test.

## Host integration

For core commands on the installed CLI use `vitryc` in place of `python3 -B run.py`. Install **this project's wheel** in a clean environment, not a public package called `vitryc`. The private distribution is `vitryc`; see [migration](Migration.md) before upgrading. Source installs use `python3 -m pip install .` in an active virtual environment. [Mac instructions](../MAC_SETUP.md) cover the separate Docker workbench.

```python
from vitryc import Observer, replay

obs = Observer('run-42')

def lookup(order):                # Host-selected callback, not a model-chosen function
    return {'order': order, 'state': 'pending'}

answer = obs.invoke('read-1', 'order_status', {'order': 'fictional-42'}, lookup)
raw = b'{"status":"pending"}'    # In production retain the actual final message bytes
head = obs.finish(raw)['checkpoint']
trace = obs.export()
assert replay(trace, checkpoint=head) == obs.state()
```

The generic observer needs no response schema. The signed **claim checker** is narrower: it supports two structured refund propositions. Use `vitryc.correlate` only with that simulator and the `simulate_refund` binding in [vitryc_run.py](../vitryc/observation/vitryc_run.py). `vitryc.Vitryc` is the existing project SDK, not a second observer.

- `invoke` runs one synchronous callback with JSON keyword arguments. Normal return means `ok=True` even for a returned business rejection. Exceptions record a failed return without its message and propagate. A non-JSON or oversized return leaves the attempt pending: do not retry a side effect just to obtain a record. The host must validate and authorize operations first.
- For async, streaming or provider-specific outcomes, instrument dispatch with `obs.call(id, tool, args)` and record the terminal status with `obs.result(id, tool, value, ok=...)`. Use unique attempt IDs, including on retries. Record results in arrival order. A missing result stays pending. A final response closes capture. No automatic callback discovery, network interception or background agent monitoring.
- `obs.export()` returns a copy, not durable storage. Save it in private host storage at each required boundary. `Observer.resume(saved, checkpoint=trusted_head)` validates and restores the prefix without retrying pending work. `replay(saved, step=n, checkpoint=head_at_n)` reads that prefix only. The trace's own digest detects accidental edits, not wholesale replacement. A checkpoint kept only beside the trace is not independent custody. Protect identifiers and low-entropy payload digests as sensitive metadata.
- Bound per observer: 256 events including final response, IDs up to 128 characters, 64 KiB per normalized JSON payload or final byte string. Digests use sorted compact Python JSON, not cross-language canonicalization. The final response uses the original bytes. Preserve capacity for the final event. No global ordering across independent observers.

## Optional neural layer

In an environment with PyTorch and NumPy installed, run:

```sh
python3 -B run.py runtime-demo ./case84-model --neural > case84-model-summary.json
head=$(python3 -c 'import json;print(json.load(open("case84-model-summary.json"))["trace_checkpoint"])')
python3 -B run.py trace case84-model/trace.json --checkpoint "$head" --neural-report case84-model/neural.json
```

A small fixed-seed CPU network chooses between two harmless local lookups. The demo compares the output with and without hooks and aborts on a difference. The model does **not** authorize a refund. `probe` observes selected PyTorch linear layers once; `obs.neural(metrics)` binds a diagnostic digest to the trace. `verify_neural` checks the reports in order, not their truth. [Probe contract and code example](Neural-probe.md). The standard wheel and container do not install PyTorch, download weights or reveal hosted model internals.

## Mathematics under the hood

For each observation prefix, let $C_t$ be the set of attempted IDs and $S_t,F_t$ the disjoint sets with successful and unsuccessful terminal replies. Each reply must follow its own matching call. Then

$$P_t=C_t\setminus(S_t\cup F_t),\qquad |C_t|=|P_t|+|S_t|+|F_t|.$$

The observer updates pending IDs as events arrive. A separate batch reader groups events by ID, compares positions and subtracts completed IDs. They must agree at every cut. The chain starts from the format and run ID and binds the previous digest and each new event. No event has the authority to certify its own completeness. The response pair (Dyad) remains $\Omega_t=(Y,V(Y,K,E_t))$; a new measurement cannot grant a missing approval. The optional neural check records the last-vector residual $\|y-(Wx+b)\|_\infty$ against a CPU float64 reference, not a probability of correctness.

| Check | Result and limit |
| --- | --- |
| [Experiment 84](../reports/runtime-84.json) · [plan](Argus-84-plan.md) | All 19,608 short words: 90 valid, 19,518 rejected, zero disagreements. Counting alone would allow 2,756 invalid words. Not a deployment error rate. |
| [Archive replay](Argus-archive.md) | 697 tool calls across 256 retained Qwen sessions. All 1,394 intact and 2,532 altered prefixes matched. No new Qwen inference. |
| `uv run --no-project --with z3-solver==4.13.3.0 python tools/prove_integrity.py` | Checks count conservation and pending-ID set transition by induction plus previous formula checks. A faulty update admits a counterexample. Abstract formulas, not proof of the Python process or external services. |
| `python3 -B -m tools.measure_runtime` | Local 32-call microbenchmark, 101 paired repeats after five warm-ups. A sample run added 14.94 µs/call, 8,148 bytes per compact trace. Small JSON callbacks only; excludes disk, network, neural hooks and signed verification. Remeasure on your system. |

## Project structure review

The source and tests mirror each other. For example, edit `vitryc/observation/compare.py` and run `python3 -B -m unittest discover -s tests/observation -p test_compare.py`. From an activated development environment use `python3 -B -m unittest discover -s tests` for all groups.

| Function | Implementation and local data | Tests |
| --- | --- | --- |
| Capture, compare, persist and replay | [observation](../vitryc/observation/) · observer, neural probe, runtime graph adapter, signed demo, trace commands | [observation](../tests/observation/) |
| Permissions and claims | [authorization](../vitryc/authorization/) · guard, signatures, lifecycle, integrity, delegation | [authorization](../tests/authorization/) |
| Shared storage | [journal](../vitryc/journal/) · graphs, SQLite, reviews, governance, backups | [journal](../tests/journal/) |
| Policy and evidence planning | [rules](../vitryc/rules/) · evaluator, contracts and registry JSON, acquisition | [rules](../tests/rules/) |
| External observations | [integrations](../vitryc/integrations/) · Git, CI, OTLP, coding fixtures, PoC adapter | [integrations](../tests/integrations/) |
| [Developer use cases](Use-cases.md) | [use_cases](../vitryc/use_cases/) · exportable contracts and trace templates; legacy payments simulation | [use_cases](../tests/use_cases/) |
| Benchmarks | [studies](../vitryc/studies/) · registry, replay studies and immutable input fixtures | [studies](../tests/studies/) |
| Local interfaces | [web](../vitryc/web/) · HTTP handlers, GraphQL schema and resolvers, HTML and access | [web](../tests/web/) |

The package root keeps the SDK, CLI entry point, shared parsing, workspace selection, and health check. Thin imports keep common 0.16 module paths working; implementation imports for new code should use the groups above. The public `from vitryc import Vitryc, Observer, replay, compare_traces, probe` entry point stays stable. [Check your wheel environment](Namespace.md) before integrating it.

Keep shared scripts in `tools/`, examples in `examples/`, outputs in `reports/` and the original study material in `research/`. They have different lifetimes and are not dependencies of the core SDK. The Qwen runtime file commitments and the project journal use the same observation implementation. [Compare two traces](Runtime-journal.md#compare-two-observations).

The public API and implementation now live in a single package. The active CLI uses the same runtime as the SDK. `engineering/` has a separate research environment; do not install it for the standard observer. `research/` contains working copies (see [originals and migration](Migration.md)) and dominates source archive size and is deliberately absent from the wheel and normal container. Use the full source ZIP for the archive audit. `dist/`, temporary captures and real ledgers are not source artifacts. Keep live runs outside the checkout. [Runtime exports](Runtime-journal.md), OTLP and graph history now share one project journal, catalog and backup path. They retain distinct semantics. Use `trace-save` explicitly; the SDK never writes in the background.

**Maintenance:** `make observer` runs the short verifier. `make audit-agent` checks the retained agent report, commitments, prefix states, and a project backup/restore without loading weights. `make audit-runtime` checks the retained archive and host observer tests. `python3 -B run.py reports --check` verifies all report snapshots without regenerating them. `make check` exercises the container; host OpenSSH and optional tensor tests need their own environment. [Developer setup](Developer-quickstart.md) · [Historical research index](../research/README.md) · [Evidence and permission](Trust-contract.md).
