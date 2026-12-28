# Recovering Studio 129's local database

**Use the [Studio CLI](Studio-129.md) for a complete backup.** It includes the private `local.json` owner credential alongside the database copy. The low-level Python functions below cover only the PostgreSQL subdirectory (`<home>/postgres`); do not use the top-level installation directory for them.

**Stop Studio before backing up. Restore into a new directory, never over the original.** This is an offline physical copy for the private alpha, not an export format. It includes the entire managed PostgreSQL cluster: projects, memberships, access-token records, captures, playbacks, reviews, activity, configuration and WAL. Protect it as carefully as the live database. It does not include your app, environment, separately saved tokens or other files outside PostgreSQL.

## Operator procedure

Use the same non-root OS account, machine, Studio build and Python 3.12 virtual environment as the original. Run from the repository root. The examples use **directories**, not filenames. Replace `live` with the exact root previously passed to Studio, not the `studio-pg16` subdirectory. Pick fresh sibling paths on a trusted local filesystem, with space for a full copy at each step.

1. Stop the application and wait for it to exit. Do not copy a running data directory or remove `postmaster.pid`.
2. Make a new snapshot. Keep the previous known-good snapshot until the new one has passed a restore drill.

```python
from pathlib import Path
from studio.cluster import backup

live = Path.home() / "my-studio"
snapshot = Path.home() / "my-studio-backup-001"
backup(live, snapshot)
```

3. Restore to a different empty root. Verify the recovered database **before** changing which root Studio uses. This example checks the project revisions; compare with your expected projects, then open Studio on the recovered root and verify a known case and its review history.

```python
from pathlib import Path
import psycopg
from studio.cluster import database, restore

snapshot = Path.home() / "my-studio-backup-001"
recovered = Path.home() / "my-studio-recovered-001"
restore(recovered, snapshot)
with database(recovered) as dsn, psycopg.connect(dsn) as db:
    print(db.execute("SELECT project_id, revision FROM studio_sync.revisions").fetchall())
```

4. Choose one live root. Changes since the snapshot are **not** merged or replayed. In particular, a restore can undo revocations or permission changes. Reconcile access and re-revoke or rotate credentials as needed before letting anyone reconnect. Keep the original untouched for rollback.

## Python API and failure behavior

- `studio.cluster.database(root: Path)` is a synchronous context manager yielding a `str` owner DSN for `postgres`. It starts nothing on import, initializes an absent or empty private root, or reopens the managed cluster. **A typo can create a fresh database.** This API does not install the Studio schema. Close connections inside the context; the socket and DSN expire on exit. Commits survive restart, unfinished transactions are rolled back.
- `studio.cluster.backup(root: Path, destination: Path) -> None` requires a stopped, cleanly shut down cluster. It stages and checks a full copy, then publishes `destination/studio-backup-1` by rename. Keep the whole destination, including its SHA-256 checksum and empty subdirectories.
- `studio.cluster.restore(root: Path, source: Path) -> None` takes the **new root first**, snapshot directory second. It checks the snapshot, copies and verifies the staged files, and publishes `root/studio-pg16` by rename. It neither starts PostgreSQL nor edits the original cluster. No overwrite mode exists.
- Use dedicated operator-owned directories with mode `0700` under trusted parents. Output directories may be absent or empty. Do not nest paths, use links, share the directories with other tools or rename them during operation. These calls take nonblocking exclusive directory locks; an active root is an error, not a request to stop another server. On error, do not promote the output. A failed or interrupted operation can leave an empty directory or staging files; inspect them and retry with a new path.
- The supervisor starts a foreground postmaster, waits for a real connection and requests fast shutdown through its own child handle on context exit or loss of the application's control pipe. It does not kill by PID file. If interrupted, allow shutdown to complete. For an unclean stop, reopen the original with `database()` to let PostgreSQL recover, then exit cleanly before retrying backup. If startup fails or another server may still be running, preserve the directory and investigate the error instead of deleting lock files.

## Scope and verification

The managed path targets macOS and Linux with `pgserver==0.1.4` and `psycopg[binary]==3.3.11` installed in the virtual environment. No Docker, system PostgreSQL, TCP listener or network service is required. Unset `PGSERVICE`; use a clean libpq environment. PostgreSQL uses a short private socket directory under `/tmp`, local trust authentication and a superuser DSN. **Other processes running as your OS user are trusted.** Never expose the DSN to browsers or customers. The bundled PostgreSQL 16.2 is for this private alpha, not production. For external DSNs, use a supported patched PostgreSQL release and its own backup/restore procedures.

Snapshots are unencrypted. SHA-256 detects accidental changes, not malicious substitution. PostgreSQL files can contain executable configuration: restore only your own trusted snapshots. No external tablespaces, cross-platform migration, major-version upgrade, online backup, point-in-time recovery or automatic off-machine protection. Keep a separately protected copy against disk loss and rehearse recovery on a compatible host.

Run `python -m unittest -v studio.tests.test_cluster` in the Studio environment. The drill uses temporary roots and real PostgreSQL: commit, restart, back up, change the original, restore independently and verify the earlier rows. It also checks private socket settings, lock contention, abrupt app exit, unsafe paths and corrupted backups. Linux was exercised for this build; macOS requires a local rehearsal.
