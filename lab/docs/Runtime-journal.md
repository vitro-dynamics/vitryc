# Runtime journal

`vitryc.runtime_journal` stores an observer export in the active project's `history.sqlite3`. It uses the same run catalog, version checks and backup/restore operations as contract evidence. Choose a run ID not already used by a different graph. A runtime graph records what the host reported, **not** whether a business action occurred.

## CLI and SDK

```sh
python3 -B run.py init review84
python3 -B run.py --project review84 trace-save reports/qwen-agent.json --agent-report --expected-version 0
python3 -B run.py --project review84 trace-load qwen-agent --version 1 > observed.json
python3 -B run.py trace observed.json
python3 -B run.py --project review84 backup review84-backup
python3 -B run.py restore review84-backup review84-restored
python3 -B run.py --project review84-restored trace-load qwen-agent --version 1
```

Use a new directory for the project, backup and restore. The offline example verifies the two included neural summaries against the bundled trace, not a third-party attestation. Omit `--agent-report` for a plain trace. For independent verification pass `--checkpoint` from trusted retention to both save and load. A successful import is not a passing answer.

```python
from vitryc import Vitryc, Observer

client = Vitryc("review84")
obs = Observer("second-run")
pin = obs.call("a", "lookup", {"item": 42})["checkpoint"]
saved = client.save_runtime(obs.export(), expected_version=0)
trace = client.load_runtime("second-run", version=saved["version"], checkpoint=pin)
assert Observer.resume(trace, checkpoint=pin).state()["pending"] == ["a"]
```

## Save a prefix, then the result

Run this example from a directory where `demo-project` does not yet exist. For an existing project skip `initialize`.

```python
from vitryc import sdk, workspace
from vitryc.journal import history
from vitryc.observation import runtime, runtime_journal

sdk.initialize("demo-project")
with workspace.using(sdk.open_project("demo-project")):
    observer = runtime.Observer("job-7")
    observer.call("a", "lookup", {"item": 42})
    first = runtime_journal.save(observer.export(), expected_version=0)

    observer.result("a", "lookup", {"found": True})
    pin = observer.finish(b"Found it.")["checkpoint"]
    saved = runtime_journal.save(observer.export(), expected_version=first["version"])

    trace = runtime_journal.load("job-7", saved["version"], checkpoint=pin)
    assert runtime.replay(trace)["succeeded"] == 1
    graph = runtime_journal.project(trace)  # No write
    assert history.snapshot(graph, "call:a", at=3, seen=1)["status"] == "unknown"
    assert history.snapshot(graph, "call:a", at=3, seen=2)["status"] == "clear"
```

Save the **complete export** each time. `save` returns `run`, `version` and `created`. Use zero for a new run and the current version for subsequent saves. An identical retry at that version returns `created=False`. A stale version raises `archive.VersionConflict`; a changed prefix or rewind is refused. Use another run ID for a different history. Version numbers count saves that created a new version, not runtime events.

## Compare two observations

```sh
python3 -B run.py trace-diff before.json after.json
```

Supply two plain `Observer.export()` files (or two outputs of `trace-load`), not enclosing model reports. For independent retention checks, pass `--before-checkpoint` and `--after-checkpoint`. The Python equivalent is `compare_traces(before, after, before_checkpoint=..., after_checkpoint=...)`. The function validates each trace before comparing. No tools or models run.

- `first_different_step` is one-based in arrival order, null for identical event lists. The run IDs can still differ.
- `attempt_changes` aligns matching attempt IDs and reports differences in tool, arguments, returned payload and status. Reordered returns alone change event order, not attempt contents. Use stable IDs across compared runs; a different ID is an addition or removal, not a guessed pairing.
- `response_bytes` and `neural_commitments` compare digests and say `unobserved` if either side lacks that signal. A diagnostic difference is not a claim about the cause, a change in weights, or a model error. Equal responses do not establish equal tool histories.

## Reading history

The `dag-v1` graph uses receipt steps rather than wall time. `start` at step zero records the initial checkpoint, including for an empty trace. Each event adds one row at `seen=step`:

- `call:<id>` stays at the original call step (`at`). A matching result updates its visible facts from `unknown` to `clear` (reported success) or `violation` (reported failure). A missing result remains unknown, even after a final response.
- `neural:<step>` and `response` record digests. A clear check on these targets means a commitment is present, not that a report or response is correct. Receipt order creates no causal or required edges.

The journal stores identifiers, technical outcomes and digests, not arguments, returned bodies, response bytes or neural reports. Keep identifiers free of secrets. Retain any original data needed for later verification separately. The start row leaves room for at most 255 runtime events; the 64 KiB compact graph limit can bind earlier. Oversize saves fail without truncation.

`load` reconstructs the export without running tools, replays it and checks the entire stored graph against its projection. Project backup and restore verify both graph validity and runtime-specific invariants. Use `load` after restore to additionally check an independently saved checkpoint. Keep an independent checkpoint for each version you need to authenticate. Without a trusted pin, replay detects inconsistency but cannot rule out replacement by a different internally consistent trace.
