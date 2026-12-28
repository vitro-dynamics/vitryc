# Vitryc · Local developer quick start

For the observation SDK and tool replay, start with [Vitryc systems](Vitryc.md). The SDK and CLI now share one package. See [migration notes](Migration.md).

**First question:** Did the registry publish the build that CI reviewed? One fictional release, two separately recorded sources, three knowledge times. No provider account, webhooks, model calls, CI jobs or deployment required. Do not use production evidence.

## Run the example

From an extracted source ZIP with Docker Desktop:

```sh
docker compose build lab
docker compose run --rm -T --entrypoint python lab examples/quickstart.py
```

Or install the wheel in a virtual environment (3.13 recommended). The wheel includes the verification CLI, JSON starters and SDK with no required runtime dependencies. The web UI, GraphQL and experiments require the source workbench. The example script is in the source ZIP.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ./vitryc-0.27.0rc2-py3-none-any.whl
vitryc init my-review
vitryc --project my-review validate
vitryc --project my-review claim my-review/trace.json --contract publish-v1 --at 20 --known 25
```

For a source checkout with Poetry, use `poetry sync` and prefix the CLI with `poetry run`. `init` requires a **new** directory. It writes an editable contracts.json, a synthetic trace.json and a project-wide Git ignore rule. No implicit current-directory project discovery. Use `--project` **before** the command. Without it, built-in contracts and the original VITRYC_DB/default journal are used. A named project uses its own history.sqlite3 file instead.

| Known through | Observations visible for the release at +20 | Result |
| --- | --- | --- |
| 21 | Publication says build-42; CI review not visible | unknown · obtain review |
| 25 | CI also says build-42 | clear for this contract |
| 30 | A registry correction says build-99 | violation · publish |

`at` filters occurrence time; `known` filters observation time. A correction replaces a fact only in later views. The original is not overwritten. Source names and clocks in this lab are assertions, not authenticated independent witnesses.

## Python SDK

After `vitryc init my-review`, use the following with a fresh journal. Alternatively use `Vitryc.init("my-review")` instead of the CLI initialization and constructor. See [the runnable temporary-project example](../examples/quickstart.py).

```python
import json
from pathlib import Path
from vitryc import Vitryc, VersionConflict

gx = Vitryc("my-review")
trace = json.loads(Path("my-review/trace.json").read_text())
for tick in (21, 25, 30):
    finding = gx.verify(trace, contract="publish-v1", at=20, known=tick)
    print(tick, finding["status"], finding["next"])

# Save the first observations, then append the correction.
first = {**trace, "events": trace["events"][:2]}
gx.ingest(first, contract="publish-v1", expected_version=0)
try:
    saved = gx.ingest(trace, contract="publish-v1", expected_version=1)
except VersionConflict:
    print(gx.runs())  # reconcile; do not blindly retry
    raise
print(gx.replay("release-42", version=1, at=20, known=30)["status"])  # clear
print(gx.compare("release-42", version=saved["version"], at=20, before=25, after=30))
```

The SDK returns ordinary JSON-compatible dictionaries and lists. `contracts()` lists installed rules and expected fields. `normalize(payload, contract=..., adapter=...)` validates and returns a bound graph without saving. `verify` checks the contract's actual root. `suggest` takes a trace or bound graph, cutoffs and permitted binary offers; see [planning limits](Contracts-and-GraphQL.md). `ingest` is the explicit contract write path. `runs`, `replay` and `compare` read the local archive. For legacy non-contract graphs, use the existing `history` command with an explicit target.

## Author a contract without changing Python

Start with [Contract builder](http://127.0.0.1:8765/builder) on the local service. Its draft starts as publish-v2 so you can compare against publish-v1. The **required records** rows describe the actor, policy and direct parents; leave the parents field empty for a source record. Test the three example ticks. Delete the review reference from the publication events in **Test observations**, not from the requirements, to see a missing-link finding. Restore both references before saving your intended example.

A passing simulation is **not independent evidence**: the author controls both the rules and trace. Download is enabled for a structurally valid draft, even if the simulated finding is unknown or violation. Review the result and merge just the new entry from contract-draft.json into your project's contracts.json. The draft endpoint installs nothing and accepts no journal writes. Reloading discards unsaved edits. Use the CLI for IDs containing commas, large numbers or inputs exceeding the browser request limit.

Open my-review/contracts.json. A project may add up to 64 named contracts alongside the built-ins. Copy publish-v1 to **a new version ID** before changing its semantics. An input trace must never supply the reviewer's policy selection.

- **target** identifies the root claim. Each entry in **requirements** names an expected agent label, policy ID and mandatory predecessor IDs. References must be acyclic. Supplying a context link instead of a required edge does not establish the binding.
- **policies** define immutable **known** constants and **rules**. A comparison is `[label, operator, leftField, rightField]`; use a list for conjunction, or JSON trees with `all`, `any`, or `if` (condition, then, else). Operators are eq, ne, le, lt, sum_le, in and subset. Values are identifiers, nonnegative integers and homogeneous lists. No executable expressions.
- Validate after edits. Restart the service or construct a fresh SDK client to load changes. Old saves pin rules, root and requirements. Reusing a version ID with different rules prevents replay rather than silently redefining historical decisions. Keep earlier definitions installed.
- `vitryc --project my-review validate` checks structure and rule syntax, not the truth of your domain assumptions. Locally authored contracts must have a single target and no disconnected requirements. The original built-in refund demo retains its separate notification and tagging targets. Review whether every necessary obligation is represented. Omission from the **contract itself** cannot be detected by checking a trace against it.

## Ingest and explore

For a **new run** (skip the first command if you already saved this run in Python):

```sh
vitryc --project my-review ingest my-review/trace.json --contract publish-v1 --expected-version 0
poetry run vitryc --project my-review serve --allow-ingest  # source checkout after poetry sync
```

In Docker, a named project can live inside the existing private history volume. Start this instead of the regular service while using port 8765. Run the first command only once:

```sh
docker compose run --rm -T lab init /history/my-review
docker compose run --rm -T lab --project /history/my-review validate
docker compose run --rm -T lab --project /history/my-review ingest /history/my-review/trace.json --contract publish-v1 --expected-version 0
docker compose run --rm --service-ports lab --project /history/my-review serve --container --allow-ingest
```

Visit [GraphQL](http://127.0.0.1:8765/graphql). **Contracts & runs** lists your project and journal. **Save a trace** appears only in write-enabled mode and saves a different, synthetic dispatch example when explicitly run. Browse the Mutation type or [mutation SDL](../vitryc/web/ingest.graphql). The [history viewer](http://127.0.0.1:8765/history) can load saved versions. Never publish this local service or use `--container` outside the loopback-published container. Removing the Docker volume deletes these projects.

```graphql
query Review {
  snapshot(run:"release-42", version:1, target:"publish", at:20, known:25) {
    contract status evidenceState missing next
  }
  runs { run version savedUtc }
}
```

For your own explicit save, use a fresh run ID and pass the trace as the `trace` variable:

```graphql
mutation Save($trace: TraceInput!, $version: Int!) {
  ingest(contract:"publish-v1", trace:$trace, expectedVersion:$version) {
    run version created
  }
}
```

**Write semantics.** Send the complete normalized history (up to 256 event versions and a 64 KiB compact bound bundle; HTTP also limits the request body to 64 KiB). Use expected version zero for creation, then the exact current version for appends. Checking and appending happen under one SQLite write transaction. A stale expectation, even for identical data, returns VERSION_CONFLICT. An unchanged submission at the current version returns created=false. Earlier events must be an unchanged prefix; all additions must have later observation times. Revisions may change only facts. New structural links need a new run. A successful write confirms storage, **not** that the claim passed. Query GraphQL errors even on HTTP 200. Each mutation field commits independently. Use one write per request.

GraphQL remains query-only unless explicitly enabled for a named project. The original dashboard and JSON /save endpoint still permit explicit local saves, without expected-version checks. Use `serve --read-only` to disable HTTP saves across the service. Neither flag provides authentication. Keep the project directory private. There is no multi-user isolation or tamper-proof storage.

## Connect a system

**Local Git.** On a host with Git and a complete, trusted checkout, read the committed net delta. The runtime container does not need access to your repository.

```sh
vitryc git "$(git rev-parse HEAD^)" "$(git rev-parse HEAD)" --repo .
```

This emits the reviewer Git component of a [coding bundle](Coding-timing.md), not an execution clock or CI pass. The original tools/observe_git.py now delegates to the same implementation.

**GitHub Actions export.** Use an already exported [workflow-run response](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run), not a webhook, list or CLI summary. Try [the fictional fixture](../examples/actions-run.json) from the source tree:

```sh
vitryc github examples/actions-run.json --repository fictional/shop \
  --head aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --workflow 15 --run-id 7342 \
  --attempt 2 --known 1767225700 | vitryc claim - --contract ci-v1 --at 1767225700 --known 1767225700
```

Supply expected identifiers from an independent review record, **not** from the payload under test. The adapter admits only matching repository name, SHA, workflow ID, run ID and attempt. A mismatch supplies no workflow evidence. Only a completed success or failure resolves the claim; skipped, cancelled and pending results stay unknown. The occurrence clock is the run's `created_at` in UTC seconds, not attempt completion. The observation clock is when the trusted export was acquired. Only normalized status and identifiers are retained. An explicit generic trace can bypass adapter matching: ci-v1 checks the admitted result, not provider authenticity. This offline importer does not use a token or contact GitHub. See [the separate live collector](Operations.md) for an explicit read-only request. Neither path verifies suite contents, executes a job or proves deployment.

**Custom exports.** Pass an instance implementing `EvidenceAdapter.normalize(payload)` to `gate`, `gate`, `verify`, `ingest` or `normalize`. The return value is one {run, model, events} trace. The included `EventExport` maps application names to event IDs and policies. It preserves source and input references rather than inventing missing links from the policy.

```python
from vitryc import EventExport, Vitryc

mapping = EventExport({
    "tested": {"id": "review", "policy": "artifact-v1"},
    "uploaded": {"id": "publish", "policy": "artifact-v1"},
})
payload = {
    "operation": "job-7", "model": "export-v1",
    "records": [
        {"name":"tested", "source":"CI", "occurred":10, "observed":11,
         "inputs":[], "values":{"artifact":"build-42"}},
        {"name":"uploaded", "source":"Registry", "occurred":20, "observed":21,
         "inputs":["tested"], "values":{"artifact":"build-42"}}
    ]
}
gx = Vitryc("my-review")
print(gx.verify(payload, adapter=mapping, contract="publish-v1", at=20, known=21)["status"])
```

Removing `tested` from the second record's inputs must return unknown. An adapter is trusted local code, never loaded by name from submitted data. For technical traces the existing [OpenTelemetry importer](Phase-VI.md) remains available; a successful span is not a business receipt. Test an adapter against missing data, bad correlations, duplicates, clock boundaries and late revisions before trusting it. The package does not run background collectors.
