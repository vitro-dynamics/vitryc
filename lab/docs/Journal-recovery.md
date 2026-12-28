# Local journal recovery · Vitryc 0.27 RC2

Use a private single-host filesystem with SQLite locking. This procedure covers the project registry, journal, versioned runtime evidence, policy approval rows and review notes. **Not** guard/trust ledgers, account files, keys, raw responses, original exports or proof of external effects. Keep those separately. Do not run against a live customer system without its recovery owner.

## Record an acknowledged recovery point

Stop writers and registry edits for the recovery point. Store stdout from each step in the operator's protected release record **outside** the project and snapshot. Check exit codes. Never let the agent or the copy under review supply its own expected pins.

```sh
vitryc --project pilot doctor
vitryc --project pilot backup /private/snapshots/pilot-001
```

- `journal_pin` identifies the project definitions and ordered logical data at this cut. Compare the two results; if they differ, investigate concurrent changes and make a fresh snapshot. It changes after any legitimate append, approval, note or retention cut. A missing database is different from a present one, even with zero runs.
- `manifest_pin` identifies the exact backup manifest, which contains the digests of the copied files. A new physical backup can have another manifest pin even for identical logical data. Retain both values with the project ID, monotonic recovery-point label, application version and time. These are hashes, **not signatures**. Protect the expected values and their ordering independently.
- `doctor` without a pin checks internal consistency, not whether an earlier valid journal has replaced the current one. `doctor --journal-pin` requires equality with one exact state, not inclusion of an earlier prefix. It is a read at one instant, not a lock or a guarantee about future writes. `GET /readyz` remains a shallow probe. None of these checks run implicitly on a stateless `gate`.

## After an interrupted write

1. Stop all writers and keep the original database and sidecars together. Don't unlink `-journal`, `-wal` or `-shm`. Preserve an offline copy of the entire directory before any recovery attempt. If the database is absent or truncated, restore instead of starting a new ingest.
2. On a **working copy**, not a backup directory, run `vitryc --project pilot recover-journal`. A read-only connection may be unable to roll back dirty pages. This explicit command permits SQLite's normal recovery on an existing file, then checks all stored records. It does not create a journal, rebuild damaged tables, remove rows, repair mismatches or prove a transaction was acknowledged. It cannot enforce that other writers are stopped.
3. Verify the intended cut with `vitryc --project pilot doctor --journal-pin "$JOURNAL_PIN"`. If the expected cut has changed, stop and reconcile it against independently retained receipts. A commit can survive loss of its acknowledgement: read back the exact run/version and compare it with the original submission. A version conflict alone is not evidence that **your** write succeeded. Never repeat an external action to test recovery.
4. Recheck runtime exports with previously retained run checkpoints. Before restarting, obtain operator approval for any difference. Never silently replace an expected pin with one from the suspect journal.

## Restore into a fresh destination

Use both expected values from the same recovery point, not from a new invocation of `doctor` on the suspect copy.

```sh
vitryc restore /private/snapshots/pilot-001 recovered \
  --manifest-pin "$MANIFEST_PIN" --journal-pin "$JOURNAL_PIN"
vitryc --project recovered doctor --journal-pin "$JOURNAL_PIN"
python3 -I portable/check_journal.py recovered "$JOURNAL_PIN"
```

The final command is a separate standard-library comparator distributed in the source ZIP. Exit 0 = equal, 1 = different, 2 = invalid/unreadable. It cannot validate policy decisions or authenticate the source. It imports no Vitryc code. The SDK equivalent of a deep check is `Vitryc('recovered').check_journal(journal_pin=expected)`; a mismatch raises `ValueError`.

Restore verifies the staged files before publishing `contracts.json`, the project entry point. A killed operation may leave a private reserved directory with plaintext files and `.contracts.pending`; quarantine it, never promote it by hand. Retry into a **different new directory**. Existing destinations are rejected. If the caller lost the final response, first check whether publication completed. A clean snapshot carrying `manifest.json` is not a working project: ordinary SDK/CLI journal writes are refused. Keep storage read-only using OS controls as well.

## Batch ingestion and continuity

`client.ingest_batch([(trace_a, 0), (trace_b, expected_version)], contract="publish-v1")` accepts 1–64 distinct runs with one contract and optional trusted adapter. A stale version aborts the entire SQLite transaction, not any prior effects of adapter code; use side-effect-free adapters. Results follow submission order. Flush promptly for latency-sensitive work. A lost acknowledgement still requires reconciliation. This does not compress historical versions or change SQLite durability settings.

Keep an earlier verified snapshot and its logical pin in separate custody. After legitimate additions, a simple pin equality check must differ. To require preservation instead:

```sh
vitryc --project live check-continuity earlier-snapshot --journal-pin "$EARLIER_PIN"
```

The SDK equivalent is `client.check_continuity(previous, journal_pin=earlier_pin)`. Both cuts are deeply checked in read transactions. Project definitions from the earlier cut must be unchanged, and all prior history, review and approval rows must remain in the current state. The comparator streams rows in key order, allowing additional keys between existing ones. A successful check returns the current pin and counts of additions. Retain it only after reviewing the new records. It proves **inclusion at the two observed cuts**, not uninterrupted custody, global chronology, correctness of additions, or absence of omitted upstream events. Pruned copies may fail deliberately. Stop policy edits during checks. Budget for scanning both journals.

## Limits

[Fault checks and recorded results](Resilience-87.md) cover selected process kills, SQLite quotas, contention and snapshot consistency. They do not test power loss, filesystem corruption beyond selected fixtures, distributed locks, network disks, multi-tenant isolation or automatic failover. Registry approval still spans a file replacement and a database commit: stop writers, back up before approval and reconcile the resulting registry **and** approval history after interruption. No cross-file atomicity claim. Deep checks scan all stored versions; budget time for a full read. Ordinary snapshot lock retries are bounded when continuously busy, not a global completion deadline.
