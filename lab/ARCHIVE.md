# Vitryc by Vitro Dynamics Limited · 0.28.0a1

**Historical lab notes.** For the current Poetry/Docker workflow, see [the product README](../README.md). In a full Git checkout, `make companions` builds the optional standalone tools; `make package` exports the product-only monorepo, wheel and offline tour from the current commit. Older lab services use `make lab-up` and `make lab-down`.

Check an agent’s structured answer against a recorded tool result. Check a workflow against your own rules. Replay what the evidence supported at the time. **Private preview for read-only pilots**, not an autonomous authorization service.

**Private release candidate.** [Go-to-market decision and source packaging](docs/Launch-92.md) · [Restricted Qwen3-14B sweep](docs/Readout-92.md). No open-source grant or publication yet. Do not publish this research checkout or its history.

[Typed SDK and distribution checks](docs/Release-93.md) · [GraphQL lab reference](docs/Contracts-and-GraphQL.md) · [Security and incident handling](release/core/SECURITY.md)

**Private build 128:** [Combined Studio guide](docs/Workspace-128.md) · [Five-domain test and fallback](docs/Prose-128.md) · [Authenticated desk](docs/Hosted-126.md) · [Rule builder](docs/Builder-126.md) · [Neural workspace](docs/Neural-126.md) · [Shadow evaluation](docs/Shadow-126.md). Build all offline pages together: `python -B -m showcase.workspace dist/Studio-128` (Python 3.13, TypeScript 7 on PATH). Open `Pilot.html` in that folder. Research and engineering pilots are not in the Core wheel.

**Private build 125:** [Studio and the offline review loop](docs/Studio-125.md) · [PostgreSQL / live Electric tests](docs/Electric.md) · [Planning on public workflow graphs](docs/Planning-125.md). The existing local journal is unchanged.

**Build 124 background:** [Product preview](showcase/README.md) · [Typed review SDK](docs/Review-SDK.md) · [Transfer results and benchmark corrections](docs/Transfer-123.md) · [Market check and DuckDB baseline](docs/Value-124.md) · [PostgreSQL and Electric pilot](docs/Electric.md) · [Draft Vitro copy](docs/Vitro-open-source.md). Not a public release or an autonomous approval system.

## Try it locally

In a fresh virtual environment install the supplied wheel, or `python -m pip install .` from this checkout. No required third-party runtime packages for core verification. The browser workbench, GraphQL, payment simulator and research suite are [separate source tools](LAB.md).

```sh
python -m pip install --no-index ./dist/vitryc-0.28.0a1-py3-none-any.whl
vitryc init review --use-case publish
vitryc --project review claim review/trace.json --contract publish-v1 --at 20 --known 25
```

The supplied example is `clear`: the build matches. Change `--known` to `21` for missing review evidence or `30` for a corrected build ID that violates the contract. `claim` explains the result; its exit code is **not** a decision. Use [the pinned gate](docs/Pilot-readiness.md) for explicit decision codes. `ingest` saves only on request to a local SQLite journal.

## Compare prompts before tuning

```sh
vitryc diagnose reports/tuning-91/study.json --html comparison.html
```

Open the new local file to compare replies, evidence and next tests. [Qwen3-14B example](docs/Tuning-91.md): two prompts tied overall, but one lost three payment cases. The casebook covers practical guidance, information lookup, constrained writing and simulated payment review. No inference or API credentials required for playback.

## Custom rules before model review

[Studies 115–121](docs/Review-121.md) compare two-source agreement, model-only and specialized checks on fresh claims. The [example pipeline](examples/review_pipeline.py) withholds disputed reports and routes unsupported inputs to review.

[Run the nine-rule example](docs/Use-cases.md#example-reject-a-stale-report-before-model-review) with `python3 -B -m examples.report_scope`. A trusted host checks the report against the request before sending it to a model. [Studies 111–114](docs/Scope-114.md) test that boundary separately from answer accuracy, warning scores and checkpoint rollback.

## Bring your own weights

[12-domain research findings](docs/Findings-110.md) · paired neural interventions, cross-domain corrective training, early warnings, planted faults, and the wrong-ticket test. `make audit-domains` rescored from the saved logs; `python -m neural_lab domains --help` for new runs.

[Open-weight robustness results](docs/Robustness-99.md) · eight checkpoint pins, five-model sensitivity experiment, KV group interventions and synthetic scorer calibration. Run `python -m neural_lab calibrate` without weights or `make audit-robustness` to check the saved results.

[Vitryc Neural Lab](neural_lab/README.md) is a separate, private evaluation kit. Run a local dense Qwen3 or compatible Llama-class checkpoint, or score paired decisions from a custom backend. [Study 97](docs/Transfer-97.md) tested five open-weight snapshots and found limits to the earlier payment result. No claims of generalization or production use.

## Trace a neural decision error (source lab)

[Paired attention interventions](docs/Localization-95.md) test whether exchanging a particular signal transfers an observed mistake in both directions, while matched controls stay correct. Inspect the frozen example without a model download:

```sh
python3 -B run.py localize reports/exchange-95/study.json --html exchange.html
```

A successful exchange identifies a contributor for the tested contrast. It is not a safe correction or evidence of a unique root cause.

## Diagnose answer quality

`vitryc --project review scorecard --known 30 --summary` reports coverage for registered **tasks**. Supply independently graded references for correctness; absent labels never count as successes. [How to score a project, new five-domain results and local latency tests](docs/Validation-90.md).

## Track a claim across time

[Verification tasks and playback](docs/Tasks.md) · [Model vs. process findings](docs/Playback-89.md) · [0.24 scope and limits](docs/Validation-89.md). The SDK tracks pending observations, corrections, expiration and human escalation. No model call is required.

## Check an agent answer

```python
from vitryc import Observer, verify_field

observer = Observer('job-7')
request = {'order': 'A17'}
result = observer.invoke('read-1', 'lookup', request, lambda order: {'code': 'CEDAR-82'})
response = b'{"code":"MAPLE-17"}'  # Deliberately wrong example, not a model benchmark
checkpoint = observer.finish(response)['checkpoint']
check = verify_field(observer.export(), checkpoint=checkpoint, run='job-7',
                     attempt='read-1', tool='lookup', arguments=request,
                     field='code', result=result, response=response)
print(check['verdict'])  # refuted
```

Retain the checkpoint separately at the trusted host. The tool may itself be wrong. Equality establishes only the selected field, not other statements, the source’s honesty or completion of any side effect. [What happened on 256 archived agent runs?](docs/Agent-answers.md)

## Production validation

[Task scorecard and limits](docs/Validation-90.md) · [Earlier validation](docs/Validation-88.md). Use [signed-gate](docs/Signed-sources.md) when you have independently authorized sources, counts and clocks. Unsigned `gate` has not changed. [Exact order comparisons](docs/Integer-order.md) are opt-in and have a separate Node verifier. For durable history see [bulk writes and retention checks](docs/Journal-recovery.md#batch-ingestion-and-continuity).

## Choose your next step

- [Developer contract and adapter guide](docs/Use-cases.md) · [SDK walkthrough](docs/Developer-quickstart.md) · [upgrading](docs/Migration.md)
- [Journal recovery](docs/Journal-recovery.md) · [Crash and storage tests](docs/Resilience-87.md)
- [Release checks and production blockers](docs/Release.md) · [mathematical evidence](docs/Assurance-86.md) · [standalone verifier](portable/README.md)
- [Full local lab](LAB.md) · [experiments](EXPERIMENTS.md) · [historical research](research/README.md)
