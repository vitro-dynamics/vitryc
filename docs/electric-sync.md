# PostgreSQL + Electric: runtime and review history pilot

**Status: isolated engineering prototype, not a backend switch.** The existing CLI, SDK, SQLite project journal, backup/recovery commands and observer console are unchanged. The optional code under `engineering/electric/` is not in the Vitryc wheel. No customer data or running service is needed.

Electric Sync is a read path over PostgreSQL, not a substitute write database. In this pilot PostgreSQL is authoritative for the new runtime journal. Electric can supply the list of available versions for one playback stream. It cannot authorize playback, verify evidence, make a decision or acknowledge a write.

```text
trusted host + retained checkpoint
  → RuntimeJournal.save → private PostgreSQL graph (one row per version)
                          └─ same transaction: trigger → runtime_versions
                                                          ↓ logical publication
trusted playback API ← RuntimeJournal.load          Electric shape → version picker
```

The projection contains **only** `project_id`, random `stream_id`, `version` and `event_count`. No run name, tools, graph, checkpoints, model text or payloads. Even opaque IDs and counts reveal activity; they are not public. Opening a version requires a separate, authorized read of the private graph with its independently retained checkpoint. A checkpoint commits to a run and its events, **not** the project, version number, actor identity or real-world effects. Protect the association with the project, run and version outside both stores.

## Reproduce locally

From the repository root on Linux x86-64 with `uv`, as a non-root user:

```sh
check() { uv run --no-project --managed-python --python 3.12 --with-requirements engineering/electric/requirements-check.txt "$@"; }
check python -m unittest -v engineering.electric.check engineering.electric.check_reviews
check mypy --config-file engineering/electric/mypy.ini engineering/electric
check ruff check engineering/electric
check ruff format --check engineering/electric
```

The first run downloads tools if uncached. The harness uses `pgserver`'s bundled PostgreSQL 16.2 **only for this disposable test**; use a supported, patched PostgreSQL release in deployment. It clears inherited `PG*` settings, creates a fresh cluster under a private temporary directory, disables TCP, connects by Unix socket, then stops and removes the cluster. No Docker, sudo, existing database URL, Electric account or existing project is used. The synthetic source project for the backfill test is temporary too.

What the checks establish:

- Four SQLite runtime prefixes, including an empty start, neural observation, failed tool result and final response, round-trip through the current SDK and PostgreSQL with matching checkpoints and versions.
- Competing first writers produce one commit and one conflict. Current-version retry, stale version, rewind, fork, wrong checkpoint, corrupt graph and same run name in two projects are exercised.
- The writer cannot update/delete graphs or insert projections directly. A projection constraint failure rolls back the graph. The reader cannot `SELECT` private graphs or delete projections.
- PostgreSQL's **real `pgoutput`** stream from a temporary logical slot and a table-specific publication contains the two projection inserts, not the private graph relation, synthetic labels or pins. A **mock HTTP transport** serves real projection rows across two pages and checks the exact Electric request. Wrong scope, extra fields, gaps, duplicate versions, incomplete and invalidated logs fail closed. This default check starts no Electric server; the opt-in check below does.
- Strict mypy covers all Python files here; the config permits calls into the existing untyped `archive` and `runtime_journal` validators. The wire document is the SDK's existing `Document` type, checked at runtime, not a new fully statically described event schema.

## Live check against real Electric

Use a standalone managed Python, not a system interpreter under `/usr`. The sandbox mounts the repository, Python and additional site-packages read-only under its private `/tmp`, never on top of image system directories. Run `check python -m engineering.electric.check_sandbox -v` for the offline mount and archive checks.

Opt-in, about 60 MB downloaded once and 311 MB unpacked under `~/.cache/vitryc-electric` (delete it to clean up). Needs Linux x86-64 and `bubblewrap` with unprivileged user namespaces:

```sh
check python -m engineering.electric.live -v
```

`sandbox.py` fetches the official `electricsql/electric:1.8.1` image from Docker Hub, pinned by its amd64 manifest digest, checks every layer digest and unpacks it as the calling user. No Docker, Podman or sudo. The cached copy is not re-verified on later runs. Electric 1.8.1 binds `0.0.0.0` and we found no documented bind-address option, so PostgreSQL, Electric and the test all run in one private network namespace that has only `lo`; `live.py` refuses to run otherwise. The home directory is hidden, the database password and API secret are random per run, and all state is on a tmpfs that disappears with the process namespace. **Never start the unpacked release directly on a shared host.**

Observed on 2026-12-27 with Electric 1.8.1 and PostgreSQL 16.2 in the isolated lab:

- `RuntimeJournal.save` → trigger → `pgoutput` → Electric → `shape.snapshot` returns version 1. The slot is `pgoutput`, active and `streaming` as the SELECT-only replication role, in manual publishing mode.
- A second append reaches the existing shape under the same handle, carrying an `lsn`. It was visible 2–3 ms after `save` returned. That is one row on an idle loopback, not a latency benchmark.
- A pending `live=true` long poll delivers version 3.
- Another project, a sibling stream and two mismatched project/stream pairs return only their own rows or nothing. A request without the secret gets 401; the private table gets 503 because it is not in the publication. This tests filters, **not** user authorization: anyone holding the secret can request any published row.
- Version 4 is committed while Electric is stopped. After a restart with the same storage it arrives under the original handle.
- An owner `UPDATE` of a projection makes `snapshot` fail closed. After an owner `TRUNCATE` the old handle gets 409 `must-refetch`, and a new snapshot starts under a new handle.

The first live run failed: Electric ends its initial query with a `snapshot-end` control message, which `shape.py` rejected and the old mock never sent. The reader now skips that message but still requires `up-to-date`; the mock sends it too.

Not covered: TLS, an authenticating proxy, crash (rather than clean) restarts, slot or WAL exhaustion, schema changes, load, multi-page snapshots from the real server, or a supported PostgreSQL patch release.

## Studio review notes (Build 125)

[Studio](Studio-125.md) stays offline. Its JSON export is a handoff to a trusted operator, **not** a browser connection to Electric or a command to mutate a project. The test uses the [synthetic receipt](../engineering/electric/studio-example.json) exported by the Studio DOM test, regenerates the `refund-dispute` playback with Core, and verifies it before appending. The disposable host creates an empty review shape, appends that receipt and a second note, and waits for each version to arrive from PostgreSQL through real Electric. It checks both notes in the private table, no projection for a different project, and no private table via the shape API.

`ReviewStream(dsn, project, stream, packet, pin)` requires a trusted server-side DSN, independently authorized UUIDs, a packet freshly rebuilt from the original source and the original export pin from outside the review. Never instantiate `Packet` from the reviewer's file. Issue a new random stream ID per packet. `append(receipt, submission=uuid, expected_version=n)` checks the projected findings and takes a transaction lock. Replaying the same submission ID, content and original expected version returns its original entry; conflicting reuse or a stale new submission raises `VersionConflict`. Restore the original idempotency key after an ambiguous acknowledgement. At most 255 entries per stream. `read()` revalidates every note against the selected packet. Each record contains a private byte copy of the receipt; treat all reviewer statements as unsigned. The host must separately authenticate the reviewer and record access. No tamper-proof guarantee, reviewer signatures, erasure/retention automation or detection of a fully rewritten valid history.

The synchronous trigger writes **only** project UUID, stream UUID, version and event count (equal to version) to `vitryc_sync.review_versions`. Use `shape.review_versions` only as a hint that the host should fetch again. The extra table shares a publication, not a record identity, with runtime metadata. The database reader role is powerful; do not expose its credentials or the origin to Studio. This does not migrate historical SQLite notes or store the evidence packet in PostgreSQL.

## Server-side interfaces

`journal.RuntimeJournal(dsn)` opens a connection per operation. `save(project_id, trace, expected_version=..., checkpoint=...)` returns an immutable `Receipt`; `load(project_id, run, version, checkpoint=...)` returns a validated trace. The project must be a UUID chosen by the trusted host. Save requires the complete prefix, version zero for a new run, otherwise the last committed version. A retry at the *current* version returns `created=False`; a stale version raises `archive.VersionConflict` even if the content matches. After a lost acknowledgement read back the exact version against the retained checkpoint; never repeat an external action to test recovery.

The adapter reuses runtime replay, graph validation/recovery, the 64 KiB compact bundle ceiling and the existing append-only prefix check. A transaction-scoped advisory lock on project/run covers even the absent-row case. `READ COMMITTED` reads the head after acquiring that lock. The graph insert and trigger commit together. This assumes **all** writers use the adapter. Direct SQL INSERT by a trusted writer can bypass Python semantic checks; the database owner can alter history. There is no independent journal pin, WORM store or new tamper-proofing claim.

`shape.snapshot(client, project_id, stream_id)` accepts a dedicated, trusted `httpx.Client` with the private Electric origin as `base_url`, not an end-user URL. It issues `GET /v1/shape` with a fixed table and column allowlist, `where=project_id = $1 AND stream_id = $2`, bound `params[1]`/`params[2]` and `offset=-1`. It follows handle/offset pagination and returns sorted `Version` values only on `up-to-date`. On HTTP 409, `must-refetch` or other errors discard the result and reauthorize before starting over. This is a bounded initial snapshot for an insert-only table, not a live subscription. A complete shape can still lag PostgreSQL. Never use its version as a write precondition or its absence to infer that evidence does not exist.

## Next integration gate (deployment not performed)

1. In a fresh isolated lab database with logical replication enabled, have a separate schema owner apply `schema.sql`, `reviews.sql` and then `publication.sql` once in a transaction. These are deliberately not migrations against an existing DB. The latter selects only `vitryc_sync.runtime_versions` and `vitryc_sync.review_versions` for `electric_publication_default` and sets `REPLICA IDENTITY FULL`. The test shows the split grants. Keep the app role to schema usage and SELECT/INSERT on the private table; never grant table ownership to the app. Review the trigger's definer privileges.
2. Use [manual publishing](https://electric.ax/docs/sync/guides/postgres-permissions#manual-mode-setup) with `ELECTRIC_MANUAL_TABLE_PUBLISHING=true`, default stream ID and a dedicated role with CONNECT, REPLICATION, sync-schema usage and SELECT on the two projections only. The [deployment guide](https://electric.ax/docs/sync/guides/deployment) describes direct connections, slot and cache lifecycle. REPLICATION is a powerful cluster privilege; a table-specific publication and denied SELECT are **not** a security boundary against a compromised replication role. Consider a separate projection-only cluster before handling sensitive evidence. Monitor retained WAL, lag, disk limits and slot cleanup.
3. Put an authenticated backend in front of the private origin. Resolve project and stream membership server-side on every read, enforce revocation, disallow client-defined shape parameters, keep credentials out of clients/logs and isolate caches. The sample has no proxy, RLS, user authentication or tenant authorization. UUIDs and filters are not permissions. Test actual [Shapes](https://electric.ax/docs/sync/guides/shapes), [HTTP protocol](https://electric.ax/docs/sync/api/http) and [authorization](https://electric.ax/docs/sync/guides/auth) through that backend against the pinned Electric release, including crash recovery and cross-project denial. The live check covers only the private origin.
4. Before any migration, freeze writers and independently verify an offline [journal backup](Journal-recovery.md). Import only complete runtime histories in ascending version order into a new namespace; compare each export, externally retained pin and receipt. Quarantine missing prefixes, retention gaps, unsupported identifiers or conflicts instead of silently renumbering. Keep the source immutable. During shadow evaluation the original remains authoritative; discard the shadow on mismatch. No dual-write or automatic fallback. Once a new authority receives unique writes, rollback needs explicit reconciliation.
5. Do not cut over until project registry pinning, policy approvals, notes, non-runtime graphs, multi-run transactions, retention, migration manifests, journal-wide verification, backup/restore and recovery drills are covered. None are handled here. DuckDB would only be useful for separate offline aggregate analysis; it adds no consistency guarantee to this path.
