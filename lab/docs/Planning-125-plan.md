# 125 · Before measurement: static job review

Base `9d4963450181f8ece402601610d01145bdd24ea1`. [123](Transfer-123.md)'s 0/8 planning result concerns prose. Different question: given **already supplied** job IDs, declared `needs` and an accepted set, which job dossiers could a reviewer examine next if every direct predecessor must first be accepted? Review one dossier per job definition, even a matrix or a reusable call. No execution. Ignore all conditions, events, failures, skips, runner availability, runtime expansion, environment rules and nested workflows. Not a prediction of Actions scheduling, source authenticity or deployment safety. See [GitHub's needs syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idneeds). No package resolution or translation from text.

## Frame fixed before extraction

Convenience sample of established OSS releases, chosen for likely multi-job CI, not random. Public `.github/workflows` directory via GitHub contents API, first 30 direct lowercase `.yml` / `.yaml` files in filename order per release (including edgeless graphs). Record every candidate and exclusion. Only connectivity/listing checked on pytest before freeze; no readiness measurements. No replacement repositories or outcome-based edits.

- pytest-dev/pytest 8.4.1
- python/cpython v3.13.5
- numpy/numpy v2.3.0
- pandas-dev/pandas v2.3.0
- scipy/scipy v1.15.3
- scikit-learn/scikit-learn 1.7.0
- astral-sh/ruff 0.12.0
- astral-sh/uv 0.7.13
- pypa/pip 25.1.1
- huggingface/transformers v4.52.4
- denoland/deno v2.3.6
- vitejs/vite v6.3.5

Read at most 256 KiB/file; verify git blob identity. Retain factual ID/edge metadata only plus provenance and license pointers, not steps, expressions, comments, prompts or code. Single YAML mapping document; reject aliases, duplicate keys, merges, nonmapping jobs, ambiguous IDs, duplicate references and unsupported `needs` shapes. Static ASCII identifiers `[A-Za-z_][A-Za-z0-9_-]*`, case-exact references; no case collisions, no absent predecessors, no cycles; 1–64 jobs. No inferred roots except absent `needs` or empty list. Pin offline inputs before running the SDK. Public upstream data, not blind third-party labels; simulated completion states.

## Fixed scoring and gates

* Reference: incremental residual predecessor counts and successor lists, **not graphlib** (`ready_steps` uses graphlib for cycle validation). Complete one currently ready ID at a time in ascending and descending priority, and also whole waves. Include initial and terminal. Deduplicate by completed set per file. Exhaust all reachable sets for ≤10 jobs. Fail on an unfinishable graph. Compare public `vitryc.review.ready_steps` by exact sorted tuple. Record extra/missing IDs. Also score an ordinary graphlib incremental runner retaining unconsumed IDs (strong incumbent, shared cycle machinery with SDK), and a conservative batch queue allowing only unfinished jobs in the earliest unfinished topological generation (safe but may delay work). Same snapshots, not speed tests.
* Per graph require SDK `ValueError` on an unknown predecessor, unknown completed ID and self-loop; also impossible completion of a dependent alone and a reverse edge closing a cycle on every edge-bearing graph. One deterministic first edge per graph. Synthetic corruptions, not upstream errors. Duplicate keys must be caught **before** materializing a mapping; test separately.
* Require all 12 listings, no missing in-budget source bytes, ≥90% of in-budget files admitted, ≥20 edge-bearing files across ≥6 repositories, ≥100 distinct within-file nonterminal snapshots on those graphs with some but not all jobs done, and ≥10 states on which batch misses work across ≥3 repositories. Require zero SDK and incumbent disagreements with reference and zero accepted corruptions. Any missed condition fails the combined gate; no relaxed thresholds. Report exclusions, graph-level coverage, and failure examples. No pooling as independent trials or inference back to 123. Passing supports only regression use for this structured interface, not superiority over graphlib.
