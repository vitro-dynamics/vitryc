# Local policy approval and evidence retention

Use a trusted, private workstation. Stop writers and avoid concurrent edits to `contracts.json`. These commands require a named working project (`--project` before the command). See [Operations](Operations.md) for backups and recovery.

## Review one version, then install it

For a project initialized with `vitryc init pilot`, test `publish-v2` in the contract builder and download `contract-draft.json`. It should contain **only** the new contract entry, not the trace or a replacement registry.

```sh
vitryc --project pilot backup pilot-before-v2
vitryc --project pilot policy-review contract-draft.json
```

Review is read-only. Compare the displayed `draft` with the `previous` contract in `pilot/contracts.json` (or the bundled registry). Check the root, required actors and links, rules and known values against the intended policy. Test representative passing, failing and incomplete traces. Structural validation alone does not establish correctness. Use `name-vN` with a positive decimal version higher than any installed version in that family. No overwrites, removals or built-in overrides.

After review, paste the exact `sha256` value from that output when prompted:

```sh
printf 'Reviewed sha256: '
read -r digest
vitryc --project pilot policy-approve contract-draft.json --sha256 "$digest" --by Jo
vitryc --project pilot validate
vitryc --project pilot doctor
```

The digest binds the parsed project registry and draft, not whitespace or JSON object key order. A changed draft or project registry requires fresh review. Approval adds the entry to `contracts.json` and records the contract ID, digest, operator label and UTC time in the journal's `policy_approvals` table. This can create the journal. **The label is self-declared, not authenticated.** No signatures, role checks or two-person enforcement. File owners can change both records. Restart services and reopen SDK clients to see additions. Select the new ID explicitly for a new run; existing runs keep their pinned versions.

## Recover an interrupted approval

Use local storage that supports SQLite locking, atomic file replacement and directory `fsync`. Before committing the approval, Vitryc saves the reviewed draft and approval details to `pilot/.policy-approval.pending`. It publishes the registry **only after** SQLite commits, then removes the marker. While the marker exists, normal project opens are refused. Do not delete it or edit either file. Stop services and writers, preserve the project, and run:

```sh
vitryc --project pilot policy-recover
vitryc --project pilot doctor
```

- `rolled_back`: SQLite did not commit and the original registry still matches the review. Review and approve again.
- `installed`: the journal contains the exact approval. Recovery installed the reviewed addition or verified that it was already present. No second approval is needed. The original draft file is not required.

If recovery reports conflicting records or damaged files, leave the project offline and restore a verified backup to a new directory. If there is no marker after a lost response, check the installed contract and approval before retrying. This protocol covers new approvals, not inconsistencies from older versions or manual edits.

## Make a smaller working project

```sh
vitryc --project pilot retain pilot-recent --days 30 --max-runs 100
vitryc --project pilot-recent doctor
vitryc --project pilot-recent runs
```

Use `--days N`, `--max-runs N`, or both. The age filter includes runs whose **most recent journal save** is at or after the reported UTC cutoff (rolling 24-hour days, second precision). This is not the event, observation or note time. The count limit selects the newest eligible runs, breaking ties by ascending run ID. All versions of each selected run and only those runs' review notes travel together, even when some versions predate the cutoff. The copy keeps project contracts and policy approvals. Zero eligible runs is valid.

Choose a **new directory outside the source project** on private storage with room for a full temporary backup, restored staging project and SQLite compaction. Vitryc verifies the snapshot, filters and compacts the staged journal, then checks all retained versions before writing the working project. Like restore, this does not copy starter traces or arbitrary project files. The result has no backup manifest. Keep the source until the copied findings have been checked; no source records are deleted or edited. This is a one-time copy, not scheduled expiry, secure erasure or a substitute for backups.
