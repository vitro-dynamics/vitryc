# Vitryc 0.27 RC2 · Upgrade notes

## From 0.27 RC1

No journal change. RC2 ships PEP 561 annotations; check adapters and nullable rates with your type checker. For the lab, send one explicit Content-Length with JSON, not chunked transfer. Use the [current release runbook](Release-93.md).

## From 0.26.0

This release candidate adds an opt-in pinned diagnostic CI mode and a new synthetic refund-dispute starter. No journal migration. HTML and training exports now require a new local path on a filesystem supporting hard links and use private staging. Keep sensitive data outside CI logs. Existing diagnostic exit codes are unchanged unless `--ci` is selected. [Candidate scope and release gates](Launch-92.md).

## From 0.25.0

No journal or contract migration. [Paired diagnostics](Tuning-91.md) read an explicit local study, not the project task store. HTML and training exports contain text and must be kept private. No inference runs during install, release checks or diagnostics.

## From 0.24.0

No automatic migration. Scorecards are read-only; see [scoring and local concurrency](Validation-90.md). The optional concurrent session uses SQLite write-ahead logging only on a local working project. Quiesce writers and close the session before moving files. Prefer a verified backup over copying a database file. Once a run uses [content matching](Signed-sources.md#content-matching-025-opt-in), do not operate on that lineage with older software: 0.24 does not enforce the new witness profile. Roll back to a pre-upgrade snapshot in isolation and reconcile subsequent challenges separately.

## From 0.23.0

Back up before upgrading. Existing histories and receipt semantics are unchanged. First explicit task or witnessed consumption creates its own additive tables in the existing SQLite project. [Tasks and spent challenges](Tasks.md) are included in snapshots and logical pins. Upgrade the standalone comparator as well. Older binaries cannot account for the new rows. Do not downgrade in place; restore the pre-upgrade backup in isolation and reconcile newer state, particularly spent challenges, before any reuse. A pending policy approval must be reconciled on 0.24 using `policy-recover`. `retain` refuses projects with tasks or consumed decisions rather than leaking or dropping those records.

## From 0.22.0

No automatic change to `gate`, `evaluate`, journal format, contract pins or replay. The [signed source gate](Signed-sources.md) requires a separately managed trust file, clock, challenges and terminal counts. The [exact integer evaluator](Integer-order.md) is a new opt-in diagnostic profile; not a graph-engine migration. The batch interface and [earlier-state retention check](Journal-recovery.md#batch-ingestion-and-continuity) use the existing journal. Never mix signed-gate results with unsigned gate receipts when source authentication is mandatory.

## From 0.21.0

No journal schema or backup format conversion. Use a fresh destination; keep the old wheel and original project. New backup output includes both a physical manifest pin and a logical journal pin. Older snapshots still restore without those optional flags, with **no independent proof of freshness**. See [recovery procedure](Journal-recovery.md). New writes to snapshot directories are refused. After a project registry edit, reopen existing clients before writes, checkpoints or backup. Storage-key mismatches now fail ordinary reads, not just deep inspection.

## From 0.20.1

The wheel now ships the SDK, core CLI and three JSON starters only, with no required third-party runtime dependencies. Use the full [source workbench](../LAB.md) via Compose or `poetry sync` for the HTTP server, account setup, GraphQL, payment simulation, replay of original research and experiments. These are **not** wheel commands. No policy semantics, stored formats or historical identifiers changed. `doctor` reports `graphql: not-installed` on the core wheel. Project-local history and the existing CLI decision exit codes are unchanged.

Pass raw payloads plus a trusted `adapter=` directly to `Vitryc.gate`. As before, `Vitryc.normalize` returns a bound history graph with embedded definitions, not a gate input. For selected runtime fields see [verify-field](Agent-answers.md). The SDK never infers policy from model output.

## From Argus 0.19

The private distribution and CLI are now `vitryc`. Use `from vitryc import Vitryc, Observer, replay, probe` and replace `Argus.init(...)` with `Vitryc.init(...)`. There is no installed `argus` alias. Use a clean virtual environment and the supplied wheel, not a similarly named public package. Check [package ownership](Namespace.md). No public release is implied.

## Stage a copy first

1. Keep the old environment and data intact. In the **old** installation run `argus --project OLD doctor` and `argus --project OLD backup SNAPSHOT` to a new private directory. Back up separate guard ledgers, signing material and application configuration through their own procedures, never in an evidence bundle.
2. In a new environment install `python -m pip install ./vitryc-0.27.0rc2-py3-none-any.whl`. Run `vitryc restore SNAPSHOT NEW`, then `vitryc --project NEW doctor`. Compare run inventories, known findings and separately retained checkpoints before switching. The helper `CURRENT_CLI=argus sh tools/stage_upgrade.sh OLD WHEEL STAGE` automates the copy and inventory check from the old environment.
3. Named projects retain `contracts.json` and `history.sqlite3`. `VITRYC_DB` now selects the unscoped journal; `ARGUS_DB` is a fallback. The container retains `/history/argus.sqlite3`. Keep the old Compose project name or explicitly migrate its volume. The model runner reuses `~/.cache/argus`; no duplicate model download is required.

## Compatibility

- Do **not** replace strings in committed evidence. `argus-runtime-v1`, `argus-canon-v1`, `argus-backup-v1`, signing namespaces `argus-review-v1` and `argus-refund-v1` and historical study fields are unchanged. Older source artifacts and examples may still say Argus. `export-record` and `verify-record` accept the earlier CLI spellings `canon-issue` and `canon-verify`.
- Running Vitryc without arguments now shows starting points. From source use `python3 run.py demo` for the legacy payments simulation. `init` still defaults to publishing. See [custom use cases](Use-cases.md) and the new [pinned gate](Pilot-readiness.md). The current functional package map is in [the guide](Vitryc.md#project-structure-review).
- For pre-0.16 formats, use the matching original release and its own verifier. Never change signing namespaces in old records, edit backup manifests to force acceptance, or reissue permissions.

## Provenance

The untouched pre-consolidation tree is pinned at **`argus-0.15-source`** (commit `647ba64`), also retained privately as a separate verified ZIP. No prior commits were rewritten. For an original historical verification, extract into an empty, separate directory from a Git checkout containing the tag:

```sh
original=$(mktemp -d)
git archive argus-0.15-source | tar -x -C "$original"
(cd "$original/research" && sha256sum --quiet -c SHA256SUMS)
```

The source ZIP for the current application does not carry Git history. This checkout includes editorial working copies, not a new freeze of earlier results. Names, paths, presentation labels, environment variables and method names have been normalized. The earlier office/PDF exports, captured worker patch, raw task approval and historical repository observation remain with the original snapshot. Current `coding.json`, the OTLP example and associated reports are **path-normalized illustrations** of the original records; they are not byte-for-byte evidence for a historical file path. `make recheck` uses the exact frozen suite blob and the original changed path obtained from the two historical commits. It requires development Git history.

Use `research/SHA256SUMS` for **this working copy only**. Per-study precommitments and historical manifests refer to the original study bytes; run those checks from the original snapshot. The archived Qwen tool records and behavioral shards used by the active checkers are unchanged, and those checkers still verify their input digests. A historical study identifier is not a current package name.
