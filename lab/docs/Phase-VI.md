# Phase VI · Independent evidence for coding agents

Vitryc 0.6.0 · 26 December 2026 · offline replay

**Version note:** v0.8 adds a timing gate. The archived GX-55 committer field passes the metadata check; true execution timing is unknown. Use the [current receipt contract](Coding-timing.md) for new investigations. The original Vitryc research was recovered in [v0.7](Integration.md).

**Can we check a coding agent's work?** Yes, for specified obligations. We exercised a real coding agent on this project and separately checked its Git result and behavior. The agent's completion message is not a receipt. This is a check of a proposed delivery, not autonomous code review or production monitoring.

## Five-minute walkthrough

```bash
docker compose up --build -d --wait
open 'http://127.0.0.1:8765/history#coding'
```

Select **as recorded**, **Inspect delivery**, then the first knowledge timestamp. Select subsequent observations. Keep target `delivery`. **Compare to current knowledge** calls the new `history.compare` contributed by the evaluated agent. The comparison lists changes to the whole slice; revised events are not necessarily the cause of a status change.

| Knowledge time (UTC epoch seconds) | Evidence visible for the claim | Finding |
| --- | --- | --- |
| 1798277228 | Agent delivery, no accepted reviewer receipts yet | Unknown |
| 1798277265 | Five out-of-band acceptance checks passed | Unknown: no attached Git collector receipt yet |
| 1798277369 | Reviewer Git collector confirms ancestry, a nonempty change and authorized paths | Clear for this contract |

Times refer to this reconstruction's evidence intake, not the actual start of the agent's thought process. The coordinator inspected the Git patch earlier; the third point is the arrival time assigned to the structured Git collector output. The event cutoff is the claim time. The subsequent records are observations about that claim, not assertions that tests ran before the claim. Only the first case is an observed submission. All other dropdown options deliberately alter evidence; their run IDs are separate. The browser is a full-file laboratory, not a blind review interface. Use fictional data only.

**Try to break the conclusion.** Change the dropdown to *wrong commit* or *changed suite*: a passing check for the wrong artifact cannot clear this delivery. Select *no test*: also unknown. Select *extra path* or *test failed*: violation. An incomplete Git list containing a known forbidden path is already enough for a violation. An incomplete list containing only allowed paths does not clear the change. The agent's assertion stays the same.

```bash
# Evaluate from the normalized coding evidence, or export a graph for the existing archive
docker compose run --rm lab coding vitryc/integrations/coding.json
docker compose run --rm -T lab coding vitryc/integrations/coding.json --graph > review.json
docker compose run --rm -T lab save - < review.json
docker compose run --rm lab timeline examples/coding-run.json --target delivery --at 1798277228
docker compose run --rm lab compare examples/coding-run.json --target delivery --at 1798277228 --before 1798277228 --after 1798277369
```

## What the real worker did

Task **GX-55**: in a separate Git worktree based on `a8b2d56dad9ecd1e7222b2fd0db96ff4202d209d`, implement a comparison between two knowledge cuts at one event cutoff in `argus/history.py` only. Compare the entire visible slice, including contextual events. A new observation of unchanged facts still counts as a revision. Reject reversed cuts. The allowed change was one file. The coordinating model wrote and hashed `tests/test_agent_acceptance.py` before dispatch; that uncommitted file was not included in the agent checkout. This was a local freeze, not third-party attestation or a preregistered external study.

A Claude Opus 5.6 worker returned commit `40f73326977dbad5a2ce6d718bfc33ae5240e7a8`. The parent independently checked its single parent and one changed path, inspected the patch and ran the frozen acceptance module against clean Git exports of both revisions. The original module did not export `compare`, so discovery failed at import; it did **not** fail five behavioral tests. The submitted module passed all five. The parent then fast-forwarded the local branch to the worker commit. We did not count the worker's own reported sweep as independent tests. No deployment occurred.

### Controlled substitution

| Exported Python tree | `history.py` supplied | Result |
| --- | --- | --- |
| Base | Base | Missing function at import |
| Base | Worker | 5 passed |
| Worker | Base | Missing function at import |
| Worker | Worker | 5 passed |

The trees differ only in that module. This is a reproducibility check with two distinct code states, not four independent samples. Switching just the module is sufficient to change the measured outcome in this environment. It does **not** establish authorship, code quality outside the tests, the cause of a production failure, or who is responsible for one.

- Evidence: the frozen `argus-0.15-source` tag under `trials/GX-55/` (current path labels are normalized; see [migration](Migration.md)) and `vitryc/integrations/coding.json`. The agent claim is summarized; reviewer test results were transcribed from the clean run, not signed by a CI provider.
- In the original Git checkout, `python3 tools/recheck_gx55.py` reproduces the crossover using the fixed object IDs. The source ZIP is not a Git clone and cannot regenerate those objects. With the ZIP use `docker compose run --rm --build dev python -m unittest discover -s tests -p test_agent_acceptance.py -v` to check the delivered feature.
- The crossover runner is for these two inspected revisions only. It is **not a sandbox for unknown code**. The evidence adapter never executes instructions from the JSON or runs an uploaded patch.

## Adapting a separate approved change

1. Define task ID, approved base commit, exact allowed paths and required reviewer suite IDs **before** the worker starts. Store these separately from the worker. Use full lowercase Git object IDs. The supplied test ID is the Git blob ID of one reviewer file, not a fingerprint of all dependencies or the runtime.
2. Record the candidate head and the worker's claim. In the repository being reviewed run `python3 /path/to/tools/observe_git.py BASE_SHA HEAD_SHA > /tmp/repository.json` with full commit IDs. This optional host tool uses Python and Git, not a Docker mount of the working tree. It observes the net committed tree delta, not uncommitted edits, actions outside Git, transient writes, pushes or deployment. Renames count both paths. Use a full clone with both objects. The comparison is not a record of every command the worker ran.
3. Run nominated checks on that exact head in a separately controlled test environment. Store one receipt per required check: source, head, check name, suite ID, outcome (`pass`, `fail` or `incomplete`) and observation time. Do not treat a skipped, cancelled or absent check as passed. A matched failure stands even if another pass arrives. This is stricter than some CI merge policies. Document intentional reruns under another review if necessary.
4. Assemble those records in the shape of `vitryc/integrations/coding.json`, with `repository: null` or `receipts: []` where evidence is missing. Run `docker compose run --rm -T lab coding - < my-review.json`. The source names in this lab are labels, not authentication. Store the original bundle alongside the graph for ignored records and provenance. Replay cannot detect fabricated matching receipts. In a real installation admission must independently verify provider identity, repository, runner, check configuration, artifact and permissions. No raw GitHub, T3, Claude or Codex connector is installed.
5. A delivery is clear iff a complete nonempty diff based on the approved ancestor is within the allowlist and every nominated suite has a matched pass with no matched failure. A known breach wins over missing evidence; otherwise the correct answer is unknown. This can be used across agent brands *given normalized evidence*. Only one worker and one task were tested.

## What was exercised, by experiment

| ID | Evidence and result | Important limit |
| --- | --- | --- |
| 55 | Actual OpenTelemetry Python SDK spans around two local reviews. Both reviews executed successfully; one found clear and one unknown. | SDK instrumentation covers the local evaluator, not the original agent's tool calls. |
| 56 | Real coding-agent change, frozen acceptance suite, Git collector, two-clock replay. | One scoped delivery. GX-55 is the trial identifier, not a second worker. |
| 57 | One observed receipt set plus ten controlled changes: 1 clear, 2 violations, 8 unknown. | Not 11 independent jobs. |
| 58 | Four Git states × four test states: 1 clear, 7 violations, 8 unknown; all matched the specified truth table. | Checks contract implementation, not an empirical error rate. |
| 59 | Change the self-report: unchanged finding. Replace the suite ID: unknown. | A matching source string is not proof of issuer identity. |
| 60 | Worker feature reconstructs the change from unknown to clear. A hypothetical alternative scope fails; original replay remains clear. | A separate policy fork is not a historical policy correction. |
| 61 | Graph → permitted read plan → simulated responses → added observations → graph re-evaluation. Timeout and withheld scope stay unknown. | Finite, binary observations. No automatic access to providers. |
| 62 | One real model response to six fictional invoice prompts. Six controlled local SQLite scenarios each: 12 clear, 18 violations, 6 unknown. | Not 36 model calls or external settlements. |
| 63 | Scope AND build AND (unit OR acceptance), 16 histories: 240 fee units for everything, 96 for generated, 96 for a handwritten checklist and best skip-aware priority. | Excludes setup, latency and planning CPU. |
| 63b | Compare all 24 fixed priorities with free skipping, generated planning and a conditional expert procedure across three fee schedules. | Handwritten procedure ties generated in every schedule. |
| 64 | Timed, counterbalanced plain vs assisted reviewer kit with rework and abandoned cases. | No human participants or productivity result. |

Run `docker compose run --rm lab experiment63b` or replace `63b` with any ID. JSON snapshots live in `reports/`. The automated report check never invokes a model, live processor or production CI.

### OTLP import

```bash
docker compose run --rm lab otel vitryc/studies/spans.json --known 1798277621272
```

The adapter accepts a subset of OTLP/JSON: `resourceSpans → scopeSpans → spans`, hex trace and span IDs, numeric status codes and decimal nanosecond strings. Choose one trace via `--trace-id` for multi-trace exports. `--known` is observation time in epoch milliseconds, at or after every selected span's end. Occurrence is start time rounded down to milliseconds. Technical OK is clear, ERROR a local violation and UNSET unknown **only for the rule “span reported OK”**. Attributes, names, payloads and additional span links are dropped, not redacted for use as an audit trail. Parent edges default to context. `--require-parents` adds a caller-imposed mandatory edge assumption; sampling may omit parents. A successful span is not proof of an external effect. `tools/capture_otlp.py` reproduces the local capture with the optional SDK; IDs and times will change. Its output is not needed at runtime.

### Graph acquisition math

`docker compose run --rm lab suggest examples/graph-plan.json` computes the next allowed observation. Only visible unresolved required nodes participate. Unknown fields are qualified by event to avoid collisions. Missing nodes are named rather than invented. We supply a closed response model for every missing field of the pending policies, with up to five binary fields, permission and additive cost/exposure fees. `vitryc/rules/investigation.py` composes those policies and calls `compile_plan`, then `acquire` appends fresh factual versions and re-evaluates at each knowledge tick. The reader is application code, never supplied as JSON. The current runtime example uses a simulated callback. A failed or out-of-model read stops without fabricating a fact.

The dynamic program compares stopping to each permitted read. It minimizes unresolved histories first, then total selected fee, other fee and reads. For each read, add its fee for every history reaching that state and add the two child scores. Under equally weighted independent binary replies there are at most 3^n partial assignments (not yet read, yes or no per field), not a scalable solution for arbitrary graphs. It optimizes within this evaluator and response model, not across unknown source reliability, unobserved edges or correlated distributions.

**Experiment 63b:** if the environment is local, accept a local result or a remote result corroborated by a witness. In the remote environment swap local and remote. The mode observation costs one unit. Each other observation costs c. Test all 16 histories. Each fixed priority is allowed to skip a field for free if flipping that field cannot change the decision for any remaining compatible world. That comparator is stronger than blindly evaluating conditions in order.

| c | Best of 24 priority orders | Compiled procedure | Handwritten branch |
| ---: | ---: | ---: | ---: |
| 1 | 44 | 44 | 44 |
| 2 | 80 | 72 | 72 |
| 4 | 144 | 128 | 128 |

Reading mode, then the primary check, then the fallback only after a failure and the witness only after a positive fallback costs `1 + c × (1 + 1/2 + 1/4)` on average, or `16 + 28c` across the table. The gap at c=4 is 16/144 = 11.1% vs the best fixed priority, **zero vs the expert branch**. This example was constructed and the fee sweep explored after seeing a tie. It is neither a held-out benchmark nor a mathematical novelty claim.

### Model and destination control

The worker response in `vitryc/studies/proposals.json` came from a proposal-only Claude Opus 5.6 task. In order, the fictional requests were INV-200 $47.23; INV-201 $100 less $7.50; INV-202 two $8.49 items plus $1.02 tax; INV-203 $16.97 replacing an older $18 invoice; INV-204 $0.77; INV-205 $95 less $19.25. All six proposals matched the reference. The processor simulation stores effects in memory and reads back rows by request scope. Two deliveries of one ID are not two payments. A second distinct effect, wrong amount or execution at exclusive expiry violates the rule; withholding read-back leaves the finding unknown. The application both generates and reads these simulated effects. A separate live test-mode provider remains untested.

## Decision gates before claiming value

- **Human validation:** [run the reviewer pilot](Reviewer-pilot.md) in blocks of four consenting participants. Then replicate on disjoint real tasks, randomized across workflows, measuring all assigned reviews, errors, abandoned cases, rework, setup and maintenance. Do not infer improvement from fewer lookups. Compare with the incumbent PR screen and a simple checklist, not only raw text. Proposed continuation gate: ≥25% lower active time including amortized setup without more wrong or unresolved findings. Report uncertainty and disagreement, not just a point estimate.
- **Production:** procure approved read-only exports tying task, repository, Git head, independent CI and actual artifact or deployment together. Include changes made outside the agent. Measure join failures and false clear rates. Do not deploy this lab as a merge gate.
- **Commercial:** a cheaper alternative may be existing branch rules plus a small report. Ask the budget owner to supply the most recent disputed change, review minutes and systems touched. Seek an explicitly priced pilot only if sustained review volume and dual-source evidence exist. No outreach, purchase commitments or customer savings have occurred.
- **Original work:** this checkout still lacks the original integrated Vitryc project. Compare original acceptance fixtures, normalization rules, temporal semantics and model history before merging. No parity claim.

## Prior work and product alternatives

- [OTLP specification](https://opentelemetry.io/docs/specs/otlp/) describes hexadecimal JSON identifiers and integer enum encoding. The adapter above is not a full receiver.
- [GitHub required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) already require current commit association and can count skipped or neutral statuses. Existing controls are the baseline; exact-head matching by itself is not a new product.
- [OpenAI's review of SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) illustrates why an independent test oracle can still be wrong. A five-test pass is limited to the tested contract.
- [Adaptivity Gaps for the Stochastic Boolean Function Evaluation Problem](https://arxiv.org/abs/2208.03810) studies cost advantages of adaptive evaluation. The finite example here does not by itself contribute a new theorem.
- [METR's early-2025 developer trial](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/) illustrates that perceived and measured developer productivity can diverge. It did not test this product or today's agents.
