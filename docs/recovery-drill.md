# Offline SQLite recovery drill

From the repository root, with the checkout installed (`python -m pip install -e .`):

```sh
python -B -m lab.verification.studio_recovery
```

No arguments, server, Docker, or provider credentials are needed. The drill uses a
private temporary directory, not the configured Studio home, DSN, or trace path.
It removes the source, backup and restored copies on exit. Success exits 0:

```json
{"cases": 1, "changed_backup": "rejected", "restore": "ok", "runs": 1, "spans": 1, "viewer_write": "denied"}
```

A nonzero exit means the rehearsal failed. The CLI reports only statuses, counts
or an exception type. To investigate locally, run
`python -B -m unittest tests.studio.test_recovery_drill`.

## What passes

1. Create a fresh owner and grant a viewer access. Run one synthetic calculation,
   recording its metadata in Studio and its execution in a separate trace database
   under the same run ID.
2. Stop writing with a connection still open. Use Studio's `snapshot` for the
   committed database (including WAL pages) and private profile. Copy traces
   separately with SQLite's backup API. Keep
   SHA-256 digests of the files in memory, outside the backup.
3. Check the file set and digests, SQLite integrity and foreign keys. Use Studio's
   `recover` into a new path, copy the standalone trace database there, then
   reopen both. Compare the profile, memberships, capture, pin, run, span and
   decision. The viewer must be able to read the case but **not** grant access;
   the denied write must leave memberships unchanged.
4. Change the backed-up trace database's SQLite user version. The drill must reject
   this structurally valid change before creating another restore directory.

**Scope:** Studio's SQLite backup command alone does not include traces or these
digest checks. The pair is consistent here because there are no concurrent writers,
not because the two databases share an atomic snapshot or restore. This is a
same-version rehearsal, not a backup tool for user data, authentication of backup
origin, or a test of live recovery, migrations, PostgreSQL, HTTP or hosted services.
