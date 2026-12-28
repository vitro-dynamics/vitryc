# 15E • offline, synthetic, private

Start with [report.md](report.md) and [walkthrough.md](walkthrough.md). **Human verification and authorization PENDING.** No real permissions, keys, accounts, external services or live actions. No installation or model needed. Tested Linux x86_64, Python 3.13.13 standard library via uv 0.14.0. Do not use `-O`: the checks use assertions. Work from this directory in a trusted private copy. Do not supply external inputs.

## Inspect existing evidence without running the monitor

```sh
sha256sum -c SHA256SUMS
sha256sum -c freeze.sha256
sha256sum -c methods.sha256
uv run --offline --no-project python -B recount.py evidence
uv run --offline --no-project python -B recount.py repeat
```

These commands read the study files only; uv may use its own local cache. Local hashes detect changes only against a trusted copy. They are not independent authentication or external timestamps. A mismatch, failed assertion or missing prerequisite is not a pass. No review or assent is recorded by checking the files.

## Fresh reproduction

Use a **nonexistent** output folder. This starts local processes with dedicated pipes and writes three evidence files in that folder. No shared service or port.

```sh
uv run --offline --no-project python -B run.py my-run
uv run --offline --no-project python -B recount.py my-run
cmp evidence/graph.json my-run/graph.json
cmp evidence/results.json my-run/results.json
```

Expected per run: 462 states, 42 labels, 19,404 edges, 80 use edges; 124 worlds, 898 transitions, 168 use attempts, 36 synthetic markers, 75 field worlds, 16 paired submissions; recount PASS. Both archived runs agreed byte for byte. Dispatch order for paired requests is not promised, so compare trace semantics rather than requiring identical lane ordering on other hosts. Results are per run, not pooled.

## File guide

* `protocol.md`, `freeze.time`, `freeze.sha256`: pre-test gates. `methods.time`, `methods.sha256`: source and fixture pins before scoring. Times have CT offsets. `SHA256SUMS` covers archived files other than itself, not an archive container or future run folders.
* `spec.py`: `State()` initial value, `LETTERS`, `next_state`. `check.py`: breadth-first closure and invariant checks. `evidence/graph.json`: `fields` orders each state array; `states[0]` is initial, `targets[i][j]` gives the successor index for `states[i]` under `letters[j]`. `examples` supplies witness paths. Blank frozen field means no cycle; check/decision age -1 means absent. History entries are `[snapshot+slot,checkAge,decisionAge,useAge]`. The last state bit means unresolved outcome. Labels beginning `bad` abstract nonmatching typed requests; `wrong` swaps test roles. `change` represents a delivered invalidation, not automatic detection of external changes.
* `observer.json`, `witness.json`: two static fixture sources. `fixtures.py`: commands, expected marker sequences and eight worker entry points. `monitor.py`: the separate enforcement process and memory-only sink. `run.py`: launches workers, dispatches scripts, compares concrete replies with spec after every step and checks per-world marker sequences.
* `evidence/traces.jsonl`: one row per processed request in observed order. `world` identifies a fresh ledger namespace; `step` is zero-based within the script. Paired requests share one step, batch 2. `role` is the receiving pipe's assigned origin, `msg` is its decoded input, `letter` the harness abstraction, `state` the post-state, `marker` the newly emitted synthetic marker or null, `expected` the scripted final ticket list. A full marker is `[binding,checker,checkAge,decider,decisionAge,useAge]`. `evidence/results.json` stores totals. `repeat/` contains a second whole run. `recount.py`, `recount.log` and `repeat.log` cover file-only checks and repetition. `project-checks.log` records repository bookkeeping checks only; they do not verify claims.
