# Vitryc 0.27 RC2 · private release checklist

**Current decision: read-only shadow pilot. No unattended enforcement or public deployment.** Keep the production review path in control. Use approved data and storage. Do not expose the source lab server to the internet.

## Vitro Dynamics Limited release candidate 93

Use the [RC2 release runbook](Release-93.md) for current commands. Activate the locked Poetry lab environment first (`poetry run make release-check`), with Python 3.13, uv, OpenSSH, Node and mypy 1.19.1 available via uvx. The isolated source and wheel include typed Python interfaces; the GraphQL service remains lab-only.

## Previous release candidate 92

Use the [isolated core procedure](Launch-92.md) for a private source candidate. Do **not** upload this repository, its Git history, full research archive or internal reports. `make audit-readout` verifies the cached calibration sweep without running a model; passing it does not promote the adapter. Run the source-package check separately after committing all intended public-facing files. No public license, public registry upload, production enforcement or customer-data use is approved.

## Which artifact?

- **Core wheel:** local SDK, CLI, contracts, journal and runtime checks. No required third-party runtime packages. Optional features still need their tools (e.g. OpenSSH, Git or PyTorch). Operations that contact a provider, such as `fetch-actions`, must be selected explicitly. No implicit use-case upload.
- **Isolated source candidate (`vitryc-core-*.zip`):** only committed, inventoried files and core docs. Unlicensed private preview; no research logs or history.
- **Full private lab ZIP (`vitryc-0*.zip`):** includes tests, evidence fixtures, experiments, a standalone verifier and the [workbench](../LAB.md). Use Compose or a source environment with `poetry sync` for GraphQL, accounts, dashboards and research commands. This is not the deployment artifact.
- **Existing users:** [stage the upgrade](Migration.md) on a separate copy. Preserve the old wheel, project and independently retained pins. Compare decisions, not just counts. Do not reuse a live database during rehearsal.

## Reproduce before release

From a clean checkout use the following commands. Tooling: Python 3.13 recommended, uv, Make, Poetry 2.2.1 via uvx, Node 18+ for the portable comparison. `uvx` can fetch builder dependencies; for a primed cache use `UV_OFFLINE=1`. Building and exercising the wheel does not require model weights.

```sh
make release-check RELEASE_FLAGS="--resilience --sources"  # POSIX + OpenSSH
make audit-diagnostics  # includes standing prompt coverage; no model loads or calls
make audit-tuning      # just the frozen chat and payments panel
make audit-validation  # Node BigInt, source closures and offline answer replays
make audit-answers
make audit-math
make audit-models
make audit-runtime audit-agent
poetry sync
poetry run ruff check vitryc tests tools examples run.py
poetry run ruff check --select C901 vitryc/cli.py vitryc/commands
poetry run python -B -m unittest discover -s tests
poetry run vitryc reports --check
# Separate workbench check on a Docker host:
make check
```

`release-check` builds the wheel, inspects contents and dependencies, installs offline in an empty temporary environment, verifies import and executable ownership, and exercises the **installed** CLI and SDK outside the checkout. It checks all example projects, one fixed contract digest from 0.20.1, three knowledge cutoffs, a wrong policy pin, CLI exits, a trusted adapter, no writes during evaluation, stale writes, backup and restore, and field checks including changed response bytes. To test the same wheel on another interpreter use `python -B tools/check_release.py dist/vitryc-0.27.0rc2-py3-none-any.whl` under that interpreter. A checksum only confirms bytes against a trusted copy; it does not authenticate the publisher.

`audit-answers` compares every archived row and the summary against [the retrospective report](Agent-answers.md). `audit-math` includes [the graph reference and targeted mutations](Assurance-86.md). Independent Node comparators cover an exact tracking-code profile, integer order and a [defined graph subset](Graph-parity.md). Neither these nor same-code replay certify arbitrary workflows. Run `make audit-playback` for graph parity, archived diagnostics, evidence withholding and pilot accounting. Record skipped tests; do not claim optional integrations are covered on hosts where their prerequisites were absent.

## Standing agent regression panel

[Study 91](Tuning-91.md) is required by `make check`, `release-check` and the agent/model, playback, diagnostic and answer audits. This means replay, not paid inference. Every future behavioral model comparison must include practical guidance, information retrieval, fact-preserving writing, and the payment case study. Test both current and missing evidence, preserve versioned prompts and negative controls, report per-lane regressions and cost. Any exception needs a documented scope and reason. Keep training, evaluation and payment case studies separate. Do not mutate the frozen 91 log or call its templates unseen. Storage tests and unrelated unit checks need no model runs.

## Developer boundaries

1. Choose a versioned, reviewed [contract](Use-cases.md). Configure constants, source selection and required links on the host. Make contract changes under a new ID. Store pins separately from each run. Reopen a client after an intentional policy change.
2. Translate source payloads with a trusted `EvidenceAdapter.normalize(payload)` returning `{run, model, events}`. Do not construct an observed dependency from a requirement, treat missing as success, or let the model deliver both sides of a comparison. Validate source identity, clock, scope and freshness outside this adapter when needed. Pass the adapter to `gate`, `verify` or `ingest`. `client.normalize()` returns a **bound graph** for history, not an input to `gate`.
3. Use `gate` to check a workflow and `verify_field` to compare one selected tool result with a structured response. Keep missing records separate from contradictions and infrastructure failures. Only a valid `clear` (`established` for the one field) is a passing check. A pass does not grant permission. Never infer a pass from a successful diagnostic command such as `claim` or `verify-record`.
4. Test with expected positive, negative, absent, stale, duplicate, reordered and corrected inputs. Reopen and replay saved versions. Review unnecessary holds and validate the domain mapping independently before relying on it. `verify_field` is not an arbitrary natural-language fact checker.

## Before changing the production decision

| Blocker | Evidence required |
| --- | --- |
| Source trust and coverage | Independently authenticated, scoped, fresh records; demonstrate loss detection, conflict handling and separation between agent and authority. |
| Fault recovery | Repeat the [local process and SQLite checks](Resilience-87.md) on deployment storage. Exercise real filesystem exhaustion, power loss, registry approval interruption, restore at scale and downgrade. See the [recovery runbook](Journal-recovery.md). |
| Assurance beyond the fixtures | Independently implement contract replay beyond A17. Run conformance vectors and review numerical deferrals. Record counterexamples and fix any unsupported clear. |
| Product value | Freeze representative unseen cases with independently verified outcomes. Compare the existing process and simple equal-information rules on false approvals, accusations, holds, operator minutes and tail latency. Set budgets **before** running. |
| Operations | Test the target OS and deployment build, review permissions and data retention, authenticate release artifacts, provide monitoring, fallback owner and a rehearsed rollback. |

Any unsupported clear, unexplained replay change or missing required audit evidence stops the pilot rollout. Resolve manually through the original process. The lab is single-user research tooling, not a multi-tenant service.
