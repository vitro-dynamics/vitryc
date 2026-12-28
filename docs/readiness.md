# Engineering assessment and release decision

**Private alpha.** Use for local, synthetic evaluation. No public release, automatic enforcement or enterprise rollout. The test plan and examples are included so an independent reviewer can reproduce the claims rather than rely on a screenshot.

## Audit findings and disposition

| Area | Finding | Change or remaining gate |
| --- | --- | --- |
| Architecture | The journal depended on SDK code for project opening and validation. | Journal owns both. The SDK keeps its public entry points. Continue to keep Studio and lab imports out of the engine. |
| Python SDK | First verification required writing a project. Studio reread those files on each import. | `Vitryc.starter()` validates a starter without creating a journal. Studio uses it behind its server-controlled policy list. `make setup-core` skips Node and Studio. |
| Product experience | The first screen didn't identify a useful case, and the outcome was below the controls. | Guided synthetic example, result first, trace-clock explanation, explicit review action and role-specific connection instructions. Check these with unfamiliar users on desktop and mobile. |
| Storage | An empty installation directory could trigger reinitialization. Restore didn't check the profile against the database. Project and owner creation could split. | Reopen fails on missing data. Restore requires the staged database to recognize the owner and project. Project, revision and ownership are committed together. Neither a checksum nor an owner match independently authenticates backup provenance. |
| Packaging | Reusing a build directory could ship deleted code. Restricted checkout modes could prevent non-root container reads. | Fresh, inventory-checked wheel builds and explicit Docker copy permissions. A GitHub Actions workflow in the repository specifies native and Docker jobs. A workflow definition is not a hosted test result. |
| Testing | Successful component tests did not demonstrate that imports matched persisted SDK results. | Three reference cases compare every playback frame; storage tests cover failure paths. The optional neural backend needs separate coverage with its dependencies. |
| Product fit | A policy finding can be mistaken for truth about an external system. | Keep human review, label inputs and report missing evidence. Benchmark against the existing process before discussing a rollout. |

## Validation checklist

From a fresh download: open `Vitryc.html`, run the wheel instructions in [README](../README.md), then `make setup test demo`. In the full repository, use `make setup-lab test-lab`, `make release-check RELEASE_FLAGS="--resilience --sources"` and `poetry run python -m release.check_core dist/vitryc-$(poetry version -s)-py3-none-any.whl`. Only the repository includes lab checks and Git-based packaging. The isolated release checks also require uv, Node and OpenSSH. Optional neural tests skip without PyTorch/NumPy.

Before expanding access:

1. Run Docker builds and all three test images as non-root on a Docker-enabled Linux host. Exercise foreground Studio, stop and restart using the same volume. Verify the native install on macOS, including Apple Silicon. Record host versions, errors and manual interventions.
2. Before a schema change, implement a versioned upgrade path, reject newer schemas and rehearse recovery from a previous-version backup. Current persistence tests cover the current schema, not migration between versions.
3. Conduct the [independent pilot](pilot.md). Separate task completion, execution metadata, policy accuracy and independent ground truth. Do not use demo timings as a performance claim.

## Distribution options, not a licensing decision

- **Evaluate first:** local SDK, rule checks, import, replay and Studio review in one private download. Determine which review task someone repeats without assistance.
- **Possible community edition:** SDK, local review, portable verifier and standard adapters, subject to rights-holder approval, third-party notice review, support capacity and an explicit license.
- **Potential paid work:** managed operations, organization-wide identity, retention controls, deployment support and custom integrations. Validate demand and operating costs first. These are proposals, not included enterprise features.

Do not publish this source, reserve public package names, or promise compliance, time savings, tenant isolation or payment authorization on the basis of this build.
