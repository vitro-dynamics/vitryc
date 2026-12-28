# Vitryc · experiment map

**86 · Mathematical assurance:** [pre-run criteria](docs/Assurance-86-plan.md) · [scope and results](docs/Assurance-86.md) · [counts and mutation witnesses](reports/assurance-86.json). Run `python3 -B -m tools.assurance` from source.

**85 · Model comparison (external model study, not a simulated endpoint):** [pre-run controls](docs/Conclave-plan.md) · [results and reproduction](docs/Model-checks.md) · [comparison ledger](reports/conclave-85/schism.json) · [portable rules](portable/README.md).

**0.16.0:** [84 · incremental tool observation](docs/Argus-84-plan.md) · [finite results](reports/runtime-84.json) · [archived Qwen tool replay](docs/Argus-archive.md) · [local neural diagnostics](docs/Neural-probe.md). [System map and commands](docs/Vitryc.md).

**0.14.0:** [83 · response integrity](docs/Integrity.md) · [plan](docs/Integrity-83-plan.md) · [finite comparison](reports/integrity-83.json) · [Boolean policy audit](docs/Policy-math.md) · [original behavioral recount](docs/Behavioral-recheck.md). Z3 is an optional external verification tool, not a runtime dependency.

**0.13.0:** [Exercises 73–82: signed, simulated trust lifecycle](docs/Trust-lifecycle.md). Host-only integration tests, not deterministic experiment snapshots. Run `python3 -B -m unittest discover -s tests -p test_lifecycle.py -v` with recent OpenSSH.

**0.12.0:** [Experiment 72: independent witness requirements for a one-use pre-action decision](docs/Trust-contract.md). [Finite model output](reports/trust-72.json).

**0.11.1:** [Experiments 66–71: public CI history, refund reconciliation, priced lookups, review packets, rerun attempts and split refunds](docs/Value.md). All six replay offline. No human timing or customer ROI is inferred.

**0.11.0:** [Experiment 65: early-stop baselines and public CI lookup replay](docs/Experiment-65.md).

**Working question:** Can we help an investigator reach a defensible conclusion with fewer records or less time than a straightforward reconciliation workflow, without increasing wrong answers or unresolved cases?

**0.8.0:** [Evidence contracts, bounded sufficiency and GraphQL](docs/Contracts-and-GraphQL.md). No new numbered experiments. [Coding timing](docs/Coding-timing.md) clarifies GX-55: the Git metadata predicate passes; actual execution timing is unknown. Reports 56, 57 and 60 reflect the separate timing gate.

**0.7.0:** [Original archive and unified replay](docs/Integration.md). `experiment21p` checks 64 recorded-proposal histories and 33 simulated hosted-format cases against both verifiers and the historical projection. [Report](reports/integrated-21p.json).

**0.6.0:** [Experiments 55–64 and 63b: coding-agent delivery, OTLP import, acquisition, payment controls and reviewer pilot](docs/Phase-VI.md).

**0.5.0:** [Experiments 45–54: execution graphs, evidence corrections, two-clock replay, counterfactuals and independent simulations](docs/Phase-V.md).

**0.4.0:** [Experiments 37–44: nested policies, authority chains and a blind synthetic transfer check](docs/Phase-IV.md).

**0.3.0:** [Experiments 22H–36: cross-domain policies, comparisons, replay, inference and limits](docs/Generalization.md). The earlier payment experiments remain runnable and unchanged.

## Checkpoints are not interchangeable

- **Recovered and verified:** PoC 1.1 / technical document v14 / `d69b9c4`. See [original report](research/experiments/ghost-21/report.md). The offline score reproduced exactly. A simple comparator tied on outcomes. Treat that as the strongest starting alternative, not a product win.
- **Local baseline `28f44c1`:** independent Python lab imported from `Argus-Python.zip`, SHA-256 `480269bdfd9600cc96a28d57505babf484872526da7d29fe1c6c200438b33acc`. The 12 examples and 8 tests check this implementation. Experiment 21 uses 8 invented proposals crossed with 8 scripted histories, not 64 independent model runs. The reported counts were design targets, not independent confirmation. Neither the live model nor the comparator runs here.
- **Lab 0.2.0:** 13 examples. 22A–F now each have a runnable PoC, not a finished study. Generated examples replace the baseline's six hand-written pairs. The verifier, not the history sampler, still determines the finding.

## Runnable research ledger

From the project root, after `docker compose up --build -d --wait`, run `docker compose run --rm lab experiment22a` (substitute any command below). The dashboard links run the same functions. `docker compose run --rm --build dev vitryc reports --check` compares fresh outputs to the saved reports. `tests/use_cases/payments/test_lab.py` covers the baseline; `tests/use_cases/payments/test_research.py` covers the new PoCs.

| Command | Question and implementation | Snapshot |
| --- | --- | --- |
| `experiment21` | How often must a binary decision fail when indistinguishable inputs disagree? `experiments.lower_bound` groups 48 decidable constructed cases. Minimum mistakes: 24 with proposal alone, 16 with authorization, 0 after adding destination. | [21](reports/synthetic-21.json) |
| `experiment22a` | Why unknown? `planner.histories` constructs full records for the seven ambiguous fixtures; `analyze` returns one clear and one violating witness. | [22A](reports/worksheet-22a.json) |
| `experiment22b` | What can a lookup settle? `planner.partition` groups by the evidence visible after each successful answer. Decisive = every branch settles; conditional = some; never alone = none. A lookup can still matter later. | [22B](reports/observations-22b.json) |
| `experiment22c` | What should be read first? `planner.plan` enumerates fixed subsets and recursively compares adaptive orders. Returns all tied first reads, independently optimizing expected and worst cost. | [22C](reports/costs-22c.json) |
| `experiment22d` | Can a decision be reproduced? `replay.Source` simulates permissions, scope and snapshot reads. `replay` rechecks each recorded finding with the pinned rule, including the initial unknown. | [22D](reports/replay-22d.json) |
| `experiment22e` | Does planning save reads? `comparison.compare` pairs three acquisition strategies on eight constructed cases with the same verifier. | [22E](reports/comparison-22e.json) |
| `experiment22f` | Can we measure reviewer effort? `comparison.assignments`, `review` and `score` implement a randomized 16-trial terminal pilot. The report is a protocol, **not human data**. | [22F](reports/protocol-22f.json) |
| `experiment22g` | Does the 22E counterexample generalize? `sensitivity.sensitivity` compares pages first, adaptive, and fastest first over all 286 mixes of ten incidents with the same initial evidence. | [22G](reports/ordering-22g.json) |

### 22G · Which lookup first?

**Prediction:** the 22E loss depends on which event is common and which cost we measure. The simpler fastest-first rule may explain all simulated time savings. Keep the checklist as the default unless adaptation beats a simple rule on the chosen objective without more errors or unknowns.

Start with one matching effect on a partial page and no approval. The four possible synthetic completions contain neither breach, a duplicate only, a denial only, or both. A second effect or a denial individually proves a violation. Otherwise both reads are needed. Successful reads only. The planner does not see the mix.

Let D count incidents with a duplicate and A count incidents with a denial, counting overlap in both. Reading pages first skips D approval reads (10 ms each); approval first skips A page reads (40 ms each). So approval first saves **A − D reads** and **40A − 10D simulated milliseconds**. No independence assumption is needed. Example: three duplicates and one denial in ten cases mean two extra reads but 10 ms saved.

| Adaptive vs pages first | Better | Tied | Worse |
| --- | ---: | ---: | ---: |
| Reads | 125 | 36 | 125 |
| Simulated serial latency | 256 | 6 | 24 |

These count grid points, **not probabilities**. All three methods gave the correct verdict on all four paths. Fastest-first exactly matched the planner's reads and latency; neither planning cost nor real latency was measured. A 10 ms saving in the example disappears if planning adds 1 ms per case. No evidence for preferring the planner in this family. Next test: compare against both simple orders on fresh three-source cases with failures and planning overhead. Freeze the objective and case families before tuning.

### What the model assumes

- The input is normalized and scoped per README. No external records are read. Missing destinations sample zero, one or two matching effects; missing permission samples approval or denial. For unknown execution time, sample approval start and expiry. When both are missing, also sample a longer approval. Partial histories keep the existing prefix with zero or one extra effect. Only timestamps that were missing may be filled. Delivery-only input carries no reliable payment count. Disagreeing copies of one ID require reconciliation instead of guessed histories.
- A13 has six equally weighted constructed histories, not empirical frequencies. Destination first takes one read in four and two reads in two: **4/3 expected, 2 worst**. Both fixed sources cost 2. Without destination, no permitted plan always decides. With one observed effect on a partial page and missing permission, reversing the relative prices reverses the preferred first read. These results are bounded by the chosen examples. A new dashboard step resamples from its current evidence; a single cost calculation keeps its original domain fixed.
- 22D uses an opaque synthetic account/intent/window scope and a fixed snapshot. Simulated incomplete, conflicting, refused or timed-out reads return no new evidence. This is neither a provider integration nor an authenticity or tamper-proofing mechanism. It does not yet model late arrivals across snapshots.
- In 22E **the checklist won on reads**: 12 vs 13 adaptive vs 15 fixed. Each method returned six correct, two unknown and zero wrong definitive answers. For a duplicate on a later page, adaptive tried a cheaper authorization first; the checklist saw the duplicate in one read. The checklist uses destination/pages → authorization → time and stops on a verdict. Adaptive replans using mock serial latency, falling back to checklist order when no guaranteed plan remains. Fixed fetches all initially relevant fields, not continuous logging. Bytes count serialized response envelopes; latency is simulated. No training/test split, independent replication, planning CPU cost or storage charge. Keep the simple checklist as the baseline.

### Run a reviewer pilot (optional)

```bash
docker compose run --rm -T lab review --seed 42 > review-42.json
```

Prompts go to the terminal, JSON to the new file. Use a fresh filename and seed for each consenting reviewer; don't enter names or real payment data. Assignments shuffle two invoice variants per family between checklist and adaptive. Enter `clear`, `violation` or `unknown`. The final output includes every completed pair, seconds after presentation, paired differences, unsupported definitive guesses, wrong answers and unknowns. No reviewer outcomes ship in this bundle. Use fresh cases and predeclare error margins before a real study. This measures reading/decision time, **not** manual record collection; matching variants and call order may reveal the condition. Interrupted runs do not produce a complete file.

### Adding an experiment

Write down the prediction, strongest alternative and failure condition first. Add a pure report function and an entry in `vitryc/studies/experiments.py:EXPERIMENTS`, a regression or counterexample test, and a dashboard link. The CLI and JSON endpoint use the registry automatically. Regenerate snapshots with `docker compose run --rm dev vitryc reports`, inspect the diff and rerun checks. Do not invent missing Experiments 1–20 or mix analyst records with generated reports.

## Walkthrough · A13: missing approval AND missing destination

A lookup can be useful without being sufficient. Try A13 in the dashboard or run this equivalent probe in the dev container:

```bash
docker compose run --rm -T dev python - <<'PY'
from vitryc.use_cases.payments.adapters import parse
from vitryc.use_cases.payments.core import verify
from vitryc.use_cases.payments.scenarios import scenario, resolve_missing_destination
initial = scenario(7)
initial['approval'] = None
print('Before:', verify(parse(initial)))
for label, example in [('none', 2), ('one', 1), ('two', 6)]:
    receipts = scenario(example)['destination']['receipts']
    updated = resolve_missing_destination(initial, receipts)
    print(label, verify(parse(updated)))
PY
```

**Observed in this lab:** initially unknown. After a complete scoped destination response:

| Result | Finding | Next step |
| --- | --- | --- |
| No effect | Clear under the safety rule | Stop. This does not mean the invoice was paid. |
| One matching effect at a known time | Unknown | Read the historical authorization. Valid at execution → clear; denied → violation. |
| Two distinct effects | Violation | Stop. A single-use approval cannot authorize both. |

The destination query is useful on all three paths but is not guaranteed to finish the investigation. Compare querying approval first: approval alone cannot establish whether an effect occurred. **Do not assume destination-first is cheapest** until cost and availability are measured.

`examples/A13.json` and `tests/use_cases/payments/test_lab.py` exercise these paths and verify that the original remains unchanged. The eight Experiment 21 patterns stay fixed.

## Original exit criteria beyond the PoCs · not all met

| Stage | Build and compare | Exit test |
| --- | --- | --- |
| 22A · Generate ambiguity | Start from fully labeled histories. Hide selected observations, retaining full records only for evaluation. Define identity, time, authority and completeness explicitly. | In a small enumerated domain, each ambiguous input has two compatible histories with opposite outcomes. Preserve visible fields exactly. Separate inconsistent evidence from genuine ambiguity. |
| 22B · Choose the next observation | For each permitted query, partition compatible histories by possible response. Classify it as decisive for every successful response, useful in some branches, or uninformative. Handle failure separately. | Recover A13’s decision tree without seeing a scenario ID or label. A duplicate message count must not be treated as a stable payment ID. Report when no permitted query can help. |
| 22C · Compare costs | Compare fixed evidence sets and adaptive query orders separately. Use explicit lookup cost and latency, then vary missingness and relative prices. Keep expected and worst-case cost separate. | Check choices against exhaustive enumeration for small examples. Record ties, sensitivity to prices and cases where a fixed plan wins. |
| 22D · Acquire and replay | Use a read-only simulated source with explicit permission, scope, time coverage, stable identifiers and provenance. Test refusal, partial pages, timeouts, conflicting copies and late events. | Denied calls never execute. Absence of data never becomes a confirmed empty result. Replay reproduces each decision using its original evidence and rule version, preserving the earlier unknown. |
| 22E · Compare fairly | Freeze held-out histories by failure family, not invoice ID. Compare adaptive retrieval with a simple analyst checklist plus reconciliation and fixed comprehensive logging. Use identical permissions and source quality. | Run all methods on the same cases. Track wrong clear, wrong violation, unknown, lookups, bytes and latency separately. Charge collection and retention to the fixed method and planning to the adaptive one. |
| 22F · Test practical value | Give reviewers matched, unseen cases in randomized order. Record active minutes, rework and setup effort. Preselect one primary benefit and acceptable error/unknown margins before looking at results. | Compare paired outcomes and uncertainty across independent cases. Include all assigned cases. If safety or resolution worsens, or savings disappear after setup cost, narrow the claim or retain the simpler workflow. |

### Original integration checklist (historical)

The source was recovered in 0.7. [See the integration record](docs/Integration.md) for completed checks and boundaries. Fresh model inference remains separate.

1. Keep the original checkout separate. Check the active branch, uncommitted work and any changes after the reported commit before selecting a baseline.
2. Retrieve Experiment 16’s definitions, v14 or newer, the 33 acceptance cases and Experiment 21’s real traces, simple comparator and evaluation settings. Reproduce them before merging any lab change.
3. Compare the two implementations on identical, scoped fixtures. Document differences in effect identity, timestamp boundaries, missing evidence and historical model context. Preserve mismatches as regression cases rather than overwriting expected values.
4. Only then decide whether to port the planner, reuse the original adapters or discard overlapping lab code. Reintroduce model inference as its own comparison; keep synthetic and model-generated results separate.

### Run log template

Date / code revision / fixture revision / claim / prediction / comparator / allowed sources / cost model / held-out families / wrong-clear count / wrong-violation count / unknown count / calls and bytes / analyst time / smallest counterexample / decision and next test.
