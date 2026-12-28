# Hosted 126 · Private Studio review desk

A synthetic, single-machine demo, separate from [offline Studio](Studio-125.md). Two reviewers can compare, submit and read attributed reviews of one server-generated playback. A third reviewer belongs to a separate control project. **This is not a deployment or a payment approval service.**

## Run on a private workstation

From the repository root, use the [Electric pilot](Electric.md) environment (managed Python 3.12, pinned `pgserver` with PostgreSQL 16.2). Use a host that permits connections to its own loopback. Keep the terminal private: it displays three bearer credentials.

```sh
check() { uv run --no-project --managed-python --python 3.12 --with-requirements engineering/electric/requirements-check.txt "$@"; }
check python -m engineering.electric.hosted
```

1. Open the printed `http://127.0.0.1:<port>` on that machine. Select **Refund**, paste Alice's token and download `dispute-S17.json`.
2. In a separate copy of `Studio.html`, choose **Open packet**, load the file, paste the displayed pin and choose **Check and open**. The independently recorded example pin in [Studio 125](Studio-125.md) should match. Compare T12 to T15, write a synthetic note and export. No Studio build handy? Use the previously captured `engineering/electric/studio-example.json` as the receipt instead.
3. On the desk, select the exported **review**, not the playback, then submit. Open the desk in a second tab as Ben and refresh history. Try Cleo's token against Refund (denied) and Control (independent history). Both projects deliberately use the same fixture; the packet hash does **not** establish project membership.
4. In the terminal enter `revoke alice`. Alice's next authorized operation is denied; the visible page checks membership every five seconds while active. Ben can still read Alice's existing note. `quit` stops this demo and discards the temporary database. Delete local downloads separately.

The interactive command uses a private PostgreSQL Unix socket and **no Electric process**. Refresh history manually. Electric listens on all interfaces, so only the isolated integration exercise below starts it. Do not expose a port, forward tokens, or point the demo at an existing database. The SQL is for an empty disposable cluster, not an upgrade.

## Verification

```sh
# Linux x86-64, bubblewrap, user namespaces, pinned Electric image (cached after first use)
check python -m engineering.electric.check_hosted --isolated  # HTTP + PG, no Electric
check python -m engineering.electric.check_hosted --live      # HTTP + PG + real Electric 1.8.1
check mypy --config-file engineering/electric/mypy.ini engineering/electric
check ruff check engineering/electric
# Optional with TypeScript 7
tsc --ignoreConfig --noEmit --allowJs --checkJs --strict --target es2022 --lib es2022,dom engineering/electric/hosted.js
```

Both checks run the server and an HTTP client together in the pilot's private network namespace. The live check creates an empty authorized shape before the first submission, then waits for versions 1 and 2 and checks the empty control project. Both exercise denied reads and writes, malformed receipts, stale writes, attributed retries, history, membership removal and database row visibility. A mock upstream additionally checks sanitized failure and revocation during a fetch. For hosts allowing local TCP, `check python -m engineering.electric.check_hosted -v` runs the PostgreSQL-only check without bubblewrap. On this shared build host the direct connection was refused; both isolated paths worked. A happy-dom smoke with mocked HTTP exercised login, file selection, submit, rendered history and removal of access. No real browser download, customer deployment or recovery test.

## Boundaries

- `GET /projects/{refund|control}/{packet|history|versions}` and `POST /projects/{refund|control}/reviews` require `Authorization: Bearer …`. No cookies, query tokens, browser storage, client-selected SQL, upstream URL, stream or shape parameters. The only unauthenticated resources are the static desk and script. Responses are `no-store`. The browser never needs a database or Electric credential.
- Each credential maps to a fixed PostgreSQL reviewer role. The host checks current project membership on every operation and again after private reads or an Electric fetch. Row policies restrict reads and inserts; the reviewer column defaults to `current_user` and reviewer roles cannot insert that column explicitly. Role attribution is **not** a human signature. Revocation blocks new requests, not data already delivered or writes already in flight. Signing out clears this page, not a copied token.
- The host selects fresh project and stream UUIDs and regenerates the known fixture through Core against a retained packet pin. POST the unchanged receipt as `application/json` (≤32 KiB), `X-Expected-Version` from PostgreSQL history length and a fresh UUID `X-Submission`. The host namespaces the key by authenticated reviewer. Retry an ambiguous submission with the same key, file and version; the page keeps these until success, file change, refresh or exit. After a conflict (409), refresh and inspect history before choosing a file again. `ReviewStream` verifies findings and handles optimistic concurrency, not the truth of notes. History checks receipts and reads authors in one database snapshot. Maximum 255 entries per stream.
- With the private client attached, `versions` returns only a list of contiguous version numbers under `versions`; disabled returns `null` and unavailable returns 503. The page polls snapshots; this is neither push nor a write acknowledgement. Only PostgreSQL history determines the next write version. No private receipts, pins or reviewer names enter the publication.
- Trust the host, code, local account and private terminal. This demo uses plain loopback HTTP, disposable bearer tokens and trusted local database sockets; no TLS, identity provider, rate limiting, audit trail, durable backups, tamper protection or production retention. Use synthetic data only.
