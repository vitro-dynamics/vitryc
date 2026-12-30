# Engineering assessment and release decision

**Private alpha.** Use for local, synthetic evaluation. No public release, automatic enforcement or enterprise rollout. The test plan and examples are included so an independent reviewer can reproduce the claims rather than rely on a screenshot.

## Product status · private evaluation

Green here means a named, reproducible behavior works within its stated scope.
It does not mean a production release, an autonomous gate or general AI correctness.

| Capability | Status and evidence | What still needs a separate check |
| --- | --- | --- |
| Observe and reproduce | **Green, local.** Capture spans, compare a stored prefix and recheck receipts with independent inputs. | A replay is not authentication of the original execution. |
| Compare a proposed answer with a record | **Green, typed claims.** [Run the stock example](claim-review.md). Guard source, subject, revision, effective time and knowledge time before evaluating one supported operator. | Arbitrary prose and compound conclusions do not fit one field comparison. |
| Signed snapshot and review receipt | **Green, offline.** Verify a detached source signature, then recompute from trusted inputs; reject a changed receipt. | A principal can still sign bad data. Live freshness, issuer provisioning and challenge consumption require a separate deployment policy. |
| Corroboration | **Green for the two-source check.** [Require distinct signed sources](claim-review.md#require-two-signed-sources), bind the same record and clocks, and withhold on disagreement or missing evidence. | Signers can share a bad upstream feed or the same operator. |
| Prevention on a reproduced failure | **Green for the [Studio WAL test](dogfood.md).** Two counterbalanced reproductions, sham, reversion and clean controls. SQL agreed on 12/12 outcomes. | Not unique causation, an accuracy advantage over SQL, or prevention under untested conditions. |
| Controlled agent experiments | **Green, local fixtures.** [Compare models or screen upstream edits](experiments.md). Recorded runner failures stay visible. | Test against approved real providers and production-shaped traces before using provider-specific findings. |
| Neural localization | **Limited.** Repeated single-token residual exchanges, sham, complement and donor controls on pinned open checkpoints. [Bring another registry](../lab/neural/README.md#run-the-same-intervention-on-your-own-two-registries). | A signal on one panel does not establish a general cause; some checkpoints cannot answer the native comparisons. |
| Production rollout | **Not cleared.** Local builds and fixture checks are necessary, not sufficient. | See the deployment and independent-user gates below. |

The [boundary replay](../lab/neural/README.md#recheck-the-boundary-observations-with-the-product)
covers 768 previously measured proposals. The host withheld 576 for ineligible
evidence. Among 192 eligible, the claim check supported 102, contradicted 41 and
kept 49 abstentions distinct. That is regression coverage of one known equality
task with simulated status changes, not accuracy on 768 independent incidents.

On a second fixed panel (IANA IP protocols 0–3 and PubChem elements 5–8), all
440 intervention measurements repeated exactly in a fresh process. Independent
reprojection agreed on all 440 restricted A/B/C winners. Qwen3-14B met the
selective exchange criterion on 8/8 pairs but abstained correctly on 0/8 missing
records. Qwen3-4B met it on 4/8. SmolLM2-360M, TinyLlama-1.1B and Qwen3-0.6B
had no pairs with both baseline decisions correct. This supports the measurement
workflow, not general fault localization or model repair.

### Internal GitHub replay

A [frozen GitHub snapshot](ci-validation.md) through `3599d80` covered 76 workflow
runs across 46 local revisions. For the fixed assertion that both push and PR
succeeded, 29 were supported, one contradicted and 16 lacked a complete pair.
All 30 wrong-revision controls were withheld. The SQL baseline agreed. The
separate job endpoint confirmed workflow conclusions, not agent attribution,
deployment or source independence.

### Reproduce the local integration checks

- [Run the three outcome examples](outcome-review.md). The six scripted runs
  intentionally include one supported and one contradicted answer per workflow.
  In a separate greedy Qwen2.5-0.5B-Instruct run (revision `7ae557604adf`),
  both code answers were `failed` (one supported, one contradicted), two
  restore answers were outside the requested vocabulary (`No`), and both ledger
  answers were `unknown`. Four proposals therefore became abstentions. The
  agent receives deliberately incomplete signals, not an answer key.
- [Rehearse SQLite restore](recovery-drill.md). Verify the committed WAL,
  viewer permissions, and the separately restored trace. Neither this drill
  nor the SDK transport checks cover production deployment or disaster recovery.
- Run `make setup` then `make verify-studio` to exercise the built client against
  the local API. Independent developer adoption and approved live-provider trials
  remain open gates.

## Audit findings and disposition

| Area | Finding | Change or remaining gate |
| --- | --- | --- |
| Architecture | The journal depended on SDK code for project opening and validation. | Journal owns both. The SDK keeps its public entry points. Continue to keep Studio and lab imports out of the engine. |
| Python SDK | First verification required writing a project. Studio reread those files on each import. | `Vitryc.starter()` validates a starter without creating a journal. Studio uses it behind its server-controlled policy list. `python -m pip install -e .` skips Node and Studio. |
| Product experience | The first screen didn't identify a useful case, and the outcome was below the controls. | Guided synthetic example, result first, trace-clock explanation, explicit review action and role-specific connection instructions. Check these with unfamiliar users on desktop and mobile. |
| Storage | An empty installation directory could trigger reinitialization. Restore didn't check the profile against the database. Project and owner creation could split. | Reopen fails on missing data. Restore requires the staged database to recognize the owner and project. Project, revision and ownership are committed together. Neither a checksum nor an owner match independently authenticates backup provenance. |
| Packaging | Reusing a build directory could ship deleted code. Restricted checkout modes could prevent non-root container reads. | Fresh, inventory-checked wheel builds and explicit Docker copy permissions. A GitHub Actions workflow in the repository specifies native and Docker jobs. A workflow definition is not a hosted test result. |
| Testing | Successful component tests did not demonstrate that imports matched persisted SDK results. | Three reference cases compare every playback frame; storage tests cover failure paths. The optional neural backend needs separate coverage with its dependencies. |
| Product fit | A policy finding can be mistaken for truth about an external system. | Keep human review, label inputs and report missing evidence. Benchmark against the existing process before discussing a rollout. |

## Validation checklist

From a clean checkout, run `make try` on a Docker-enabled host. Exercise the [controlled experiment workflow](experiments.md), then run `make test demo`. For the optional native fallback, run `make setup` and `.venv/bin/python -B -m tests.studio.runner_journey`. Optional neural tests skip without PyTorch/NumPy.

Before expanding access:

1. Run Docker builds and all three test images as non-root on a Docker-enabled Linux host. Exercise foreground Studio, stop and restart using the same volume. Verify the native install on macOS, including Apple Silicon. Record host versions, errors and manual interventions.
2. Before a schema change, implement a versioned upgrade path, reject newer schemas and rehearse recovery from a previous-version backup. Current persistence tests cover the current schema, not migration between versions.
3. Conduct the [independent pilot](pilot.md). Separate task completion, execution metadata, policy accuracy and independent ground truth. Do not use demo timings as a performance claim.

## Distribution options, not a licensing decision

- **Evaluate first:** use [the single-node private pilot](self-host.md) on an authorized checkout. Check one nominated CI attempt against the exact commit and review the result in Studio. Keep the existing merge policy.
- **Proposed self-hostable edition:** SDK, CLI, Studio, local storage, replay, evidence verification, receipts and standard adapters. Keep local verification functional without a hosted account. Consider Apache-2.0 for this code after rights-holder approval, dependency and notice review, contribution terms and a support policy. No license is granted by this proposal.
- **Potential paid work:** managed operations, organization-wide identity, retention controls, deployment support and custom integrations. Validate demand and operating costs first. These are proposals, not included enterprise features.

Do not publish this source, reserve public package names, or promise compliance, time savings, tenant isolation or payment authorization on the basis of this build.
