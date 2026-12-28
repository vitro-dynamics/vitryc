# 125 · Which job dossiers can a reviewer take next?

**The public SDK matched an independent traversal on all 449 partially completed snapshots of workflows with dependencies. So did Python’s standard library.** The [frozen gates](Planning-125-plan.md) passed. Keep this as a regression panel for `vitryc.review.ready_steps`, not a reason to replace a working graphlib implementation. [Study 123](Transfer-123.md)'s **0/8** for planning from prose is unchanged.

The inputs are real [GitHub Actions `needs` declarations](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idneeds), but the acceptance histories and review rule are ours. Review one dossier per job ID, only after accepting all its declared predecessors. This does **not** model an actual run: for example an `if` may skip a job or allow it after failure, and a matrix can create many runs per ID. There are no upstream outcome labels, operator sign-off, free-text interpretation or authorization checks here.

## Paired results

| Exact sorted ready tuple | Partial, with edges | All states, with edges | All states, including edgeless |
|---|---:|---:|---:|
| Public SDK |449/449|539/539|2,137/2,137|
| Incremental graphlib |449/449|539/539|2,137/2,137|
| Finish a whole generation before starting the next |377/449|467/539|2,065/2,137|

The [reference](../tools/model_checks/planning_125.py) decrements counts along outgoing edges. The SDK instead checks predecessor sets against the completion snapshot. We did not use `graphlib` alone as truth: the SDK already uses it for cycle validation. The strong baseline retains previously issued, unconsumed jobs across [`get_ready()`](https://docs.python.org/3/library/graphlib.html#graphlib.TopologicalSorter.get_ready) calls. The batch baseline permitted no extra work but omitted 314 ready IDs across 72 states in just **six files**; Ruff and pip account for 63 of the 72. This is a difference in permitted concurrency, not measured time saved.

For example, [Deno v2.3.6](https://github.com/denoland/deno/blob/v2.3.6/.github/workflows/ci.yml) has `pre_build → build → publish-canary` and `pre_build → wasm`. With `pre_build` and `build` accepted, both `publish-canary` and `wasm` dossiers are ready. The batch queue offers only `wasm`. No publishing action was run or approved.

| Repository | Admitted files | With edges | Partial states with edges | Batch misses (states) |
|---|---:|---:|---:|---:|
| astral-sh/ruff |15|5|63|34|
| astral-sh/uv |6|2|11|0|
| denoland/deno |9|3|7|1|
| huggingface/transformers |30|8|163|0|
| numpy/numpy |20|5|56|3|
| pandas-dev/pandas |12|1|1|0|
| pypa/pip |4|2|52|29|
| pytest-dev/pytest |5|2|4|0|
| python/cpython |19|2|31|0|
| scikit-learn/scikit-learn |18|6|13|1|
| scipy/scipy |13|8|38|0|
| vitejs/vite |9|1|10|4|
| **Total** |**160**|**45**|**449**|**72**|

**Negative controls:** 570/570 synthetic corruptions raised `ValueError` through the public API: 160 each with a missing predecessor, unknown completion or self-loop, plus 45 each with an impossible completion or a reverse edge closing a cycle. These are not observed upstream failures. A duplicate key lost during parsing cannot be detected by the SDK. The collector rejects it before conversion; [focused controls](../tests/studies/test_planning_125.py) cover keys, duplicate edges, aliases, merges and unresolved IDs.

## Coverage and provenance

* On 2026-12-27, all 12 release listings yielded 171 candidates. The filename cap left out 10 Transformers files; all 161 in-budget blobs were retrieved and checked against Git object IDs. The 66-job `astral-sh/uv` `ci.yml` exceeded the 64-job limit. **160/161** admitted, 379 job definitions and 223 direct edges. No other exclusions. [Frozen projections](../reports/planning-125/workflows.json) give release listing URLs, filenames, sizes, blob IDs, exclusions and repository license links. Only factual metadata retained, not workflow bodies. License links identify upstream terms, not a grant to redistribute code.
* The one-off [collector](../tools/model_checks/collect_125.py) used PyYAML 6.0.3 with a string-only base loader. As an extra post-run collection check, re-read the same blob IDs with Mike Farah `yq` 4.55.1 (`.jobs | with_entries(.value = (.value.needs // []))`, sort lists and wrap singletons). All 160 projections agreed; `uv` again had 66 jobs. This cross-check is not part of offline replay or a new gate. No workflow code installed or executed, no customer data, models or GPUs.
* Exhausted all reachable completion sets on 154 graphs of ≤10 jobs. On six larger graphs used ascending and descending ready-first paths and whole waves. States are deduplicated **within file**, not independent trials. Only 44 distinct labeled edge-bearing graphs in 45 files; 1,598 states came from edgeless files. This is a convenience sample skewed toward Python projects, not a population estimate or a blind replication. Next independent test: operator-supplied acceptance histories and signed-off expected frontiers, including explicit treatment of skips and invalid state.

## Replay offline

From the repository root, no installation or network required for the panel:

```sh
python -m tools.model_checks.planning_125
python -m unittest tests.studies.test_planning_125
```

Replay checks the fixture SHA-256, recomputes the [per-file report](../reports/planning-125/summary.json) byte for byte and requires all gates. Verified on Python 3.14.4 and 3.9.25. Only the optional collector test skips without PyYAML. Measurement used `python -m tools.model_checks.planning_125 --record` once. Original study branch order: plan `b94e47a`, inputs `a648eb9`, evaluator `5215961`, then measurement. Reproducing the frozen panel is not fresh validation.
