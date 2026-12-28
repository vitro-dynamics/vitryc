# Studio 129 · PostgreSQL store

`studio.store.Store(dsn)` implements the [alpha interface](Alpha-129-interface.md). It opens one transaction per call, with no connection on import. Use Python 3.12, psycopg 3 and a dedicated, trusted UTF-8 PostgreSQL database. `install()` creates the two schemas and missing tables without clearing data. It is **not** a migration engine. Back up the database, not just the sync table.

## Authority

Only the host gets a database credential. Project roles are application roles checked by the Store, not PostgreSQL logins or row-level security policies. A database owner can read and change private data. Keep the DSN, bearer tokens, payloads, notes, backups and SQL error details out of logs and browser diagnostics.

- `create(organization, name)` returns a project UUID. The pair of labels must be unique. These labels, actors and sources are nonblank and at most 128 characters each; run and title are at most 512. Capture validation has tighter bounds.
- `issue(project, actor, role)` returns a new random 256-bit bearer token once. Only its SHA-256 digest is stored. A project cannot have two active credentials with the same actor label.
- `grant(token, project, role)` adds membership or changes that credential's role. `revoke(project, actor)` removes just that membership. Removing the last one retires the token permanently. Reissuing the label creates a different principal, not access to the old principal's other projects or retry keys. Historical actor labels remain visible. Use unique, stable labels and do not recycle them between people.
- These are trusted **operator** methods, not browser endpoints. `me(token)` reports current memberships. Each data call checks the credential and the specific project again. A viewer reads, a reviewer also appends notes, an owner also ingests either payload type. A writer only uploads captures and calls `me`.

`Unauthorized` means missing/invalid/retired credential. `Forbidden` means no membership or insufficient role, without confirming whether the project exists. `NotFound` means missing case within an authorized project or missing operator target. `ValueError` denotes invalid input. `Conflict` covers duplicate labels, conflicting run or submission reuse, a different well-formed pin, stale version or exhausted capacity. Database errors propagate separately; do not expose their messages to clients.

## Cases, reviews and sync

`ingest(token, project, *, title, source, payload)` takes **server-generated playback or already validated capture**, not an arbitrary uploaded object. Pass the capture's own source. Playback status is the final frame's finding; capture status describes execution, not policy. The store keeps canonical JSON text (at most 4 MiB), binds events to its SHA-256 pin in PostgreSQL and rechecks the hash on detail and review. Pins bind bytes, not provenance. Repeating a run in the same project with identical payload, title and source returns its original ID and pin without another event.

`append(token, project, case_id, body)` checks the exact fields, a canonical v4 submission UUID, expected version, pin, disposition and nonblank 1–2000 character note. Both playback cutoffs must be recorded `known` values with `before <= after`; both must be null for capture. Retry the **original** request including its original expected version. Within a project, only the identical request by the original principal on that case returns its previous version, even after later reviews. Changed submissions need new UUIDs and the current version. Attribution comes from the credential, never a request field.

One project revision row serializes writes and keeps multi-query reads consistent. Case insertion, event insertion and revision advancement commit together. Version zero is `ingest`; each `review` adds one case version. Ordering uses revisions, not wall clocks. Overview includes all cases (maximum 250 per project); detail includes all notes oldest first (maximum 250 per case). Activity shows the latest 250 events newest first. No page parameters. Exact retries still succeed at the limits.

Only `studio_sync.revisions(project_id uuid, revision bigint)` is intended for optional sync. It exposes project IDs and activity counts across projects, **not** a membership filter. Do not expose a sync reader directly to clients or publish `studio_private`. Authorize the chosen scope through the Store; use the cursor as a refresh hint, not permission, an expected case version or a source of evidence. Membership changes do not advance the case cursor.

## Focused checks

From the repository root, with a disposable Unix-socket PostgreSQL cluster from `engineering.electric.check.cluster`:

```sh
uv run --no-project --managed-python --python 3.12 \
  --with-requirements engineering/electric/requirements-check.txt \
  python -m unittest -v studio.tests.test_store
```
