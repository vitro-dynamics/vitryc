# Vitryc 0.27 RC2 · Private pilot runbook

For recovery after a crash and exact-state restore, use the [journal recovery procedure](Journal-recovery.md). Backups and restored projects contain plaintext data. Publication requires a new directory.

Use a trusted, single-user workstation and fictional or explicitly approved records. Bind only to loopback. [Local account checks](Pilot-controls.md) are optional and off by default. There is no tenant separation, tamper-proof log, encrypted storage, background collection or hosted service. Do not expose the port through a proxy or tunnel. The application has no need for repository credentials to start.

## Preflight and release check

From the extracted source directory with Docker Desktop running:

```sh
docker compose build lab
docker compose run --rm -T lab doctor
docker compose run --rm -T --entrypoint python lab examples/quickstart.py
docker compose run --rm -T --entrypoint python lab - < tools/pilot_smoke.py
docker compose up -d --wait
curl -fsS http://127.0.0.1:8765/readyz
```

`make smoke` runs the build, doctor, quick start and disposable pilot. `make check` adds dev checks and all report snapshots. `make recheck` separately reproduces the GX-55 code substitution, **only** in a Git checkout containing the two frozen commit objects. Those objects do not ship in the ZIP. The isolated pilot starts its own temporary server on a container-only ephemeral port, tests HTTP, GraphQL, CLI exit codes and OTLP replay, and restores three journal versions. No real credentials or external network are needed at runtime. Initial builds need package downloads. A release must pass the quick start on a read-only container with the declared temporary mount, not just on the host.

- `GET /livez`: HTTP process responding. Does not check the journal.
- `GET /readyz`: 200 when the configured service can introspect its GraphQL schema and read the journal schema, or when no journal has been created. 503 on failed checks. Includes write modes. No evidence values or local paths. Does **not** prove write permission, disk capacity, external availability or validity of every stored record.
- `vitryc --project DIR doctor`: deep read-only check, including SQLite quick_check, all stored graph versions, contract matching and append order. Does not replay original agent actions. Exit 2 on a failed check. In the workbench this also checks GraphQL. The core wheel reports `graphql: not-installed`. An empty database path is not created by checking it.
- [Investigations](http://127.0.0.1:8765/operations): newest saved version of each run, 25 at a time. Filtering is per page. Open the exact version in History to review different knowledge times. Contract findings use the pinned root and all received observations. Legacy and OTLP graphs remain **unscoped** until you pick a target. **Unavailable** is a loading or configuration problem, not a finding. This is not a live feed; refresh after an import.

## Run modes

For the server examples, use the source workbench (`poetry sync` and activate its environment) or Compose, not the core wheel. Create a **new** directory once:

```sh
vitryc init pilot
vitryc --project pilot validate
vitryc --project pilot ingest pilot/trace.json --contract publish-v1 --expected-version 0
vitryc --project pilot serve --read-only
```

Stop with Ctrl+C. Use one service per port. The equivalent project in Docker can be created with `docker compose run --rm -T lab init /history/pilot`. For example, stop the default service with `docker compose down`, then use `docker compose run --rm -T --service-ports lab --project /history/pilot serve --container --read-only`. The Docker root filesystem is read-only; `/tmp` is temporary and `/history` is the persistent named volume. The default Compose journal and a named project are distinct. Keep the Compose project name stable when moving source directories between versions (set `COMPOSE_PROJECT_NAME` to the existing project's name, visible in `docker compose ls -a`). Do not run `down -v` to upgrade.

| Configuration | UI/JSON saves | GraphQL writes | OTLP JSON |
| --- | --- | --- | --- |
| `serve --read-only` | blocked | absent | absent |
| `serve` | allowed | absent | absent |
| `serve --allow-ingest` | allowed | version checked | absent |
| `serve --allow-otlp` | allowed | absent | 1–32 traces per request |

Both allow flags require `--project` and may be combined. Neither can be combined with `--read-only`. The latter only disables **HTTP** saves for that process; a separate CLI or SDK with filesystem access can still write. For concurrent integrations use the expected-version ingestion path, not the older `/save` UI path. Never use `--container` directly on the host. Never point an untrusted application at a write-enabled review journal.

## Back up and recover

Prefer a new snapshot before upgrades or policy edits. Use private, access-controlled storage outside the working tree. The backup has plaintext policy definitions and the entire active SQLite journal, including older versions, not just the latest result. It excludes starter trace files, source exports, credentials, other projects, research, the old FastAPI store and application binaries. Keep any necessary original evidence and the matching package separately. Do not edit contracts during a backup. Restore trusted snapshots only. SHA-256 checksums detect accidental changes, not malicious replacement.

```sh
vitryc --project pilot backup /private/path/pilot-001
vitryc restore /private/path/pilot-001 pilot-recovered
vitryc --project pilot-recovered doctor
vitryc --project pilot-recovered runs
vitryc --project pilot-recovered serve --read-only --port 8766
```

Both commands require a **new destination directory**. A consistent SQLite snapshot is verified against its copied policies. An empty project may have no database. Restore validates the manifest, copies into a fresh project and checks it before reporting success. No in-place migration. Loading a saved version requires its pinned contract to match. Reinstall the matching definitions when old versions stop loading. Do not remove older definitions to fix a mismatch.

For the **default Compose journal**, export to a host directory rather than keeping the sole backup on the same volume. On Docker Desktop for Mac, from a private folder containing compose.yaml:

```sh
mkdir -p scratch/backups
docker compose run --rm -T -v "$PWD/scratch/backups:/backups" lab backup /backups/pre-upgrade
docker compose run --rm -T -v "$PWD/scratch/backups:/backups:ro" lab restore /backups/pre-upgrade /history/recovered
docker compose run --rm -T lab --project /history/recovered doctor
docker compose run --rm -T lab --project /history/recovered runs
```

For a named project insert `--project /history/pilot` **before** `backup`. The runtime uses UID 10001; bind mounts need compatible permissions. If a native Linux host refuses this mount, use a directory writable by the container user or run the CLI on a private local copy instead of opening permissions globally. Copy verified backups off the host. Test the restored version and one earlier cutoff before switching. Keep the original volume and old executable until the restored findings agree. If readiness fails, stop writes, preserve the original directory, check `doctor`, and restore the last known-good snapshot into another directory. Do not delete a journal to make readiness green.

## CI exit codes and a read-only GitHub.com collector

`claim --gate` prints the normal JSON and exits **0 clear, 1 violation, 2 input/operational error, 3 unknown**. Without `--gate`, successful evaluation still exits 0 irrespective of finding. Never treat a missing report, a failed command or an unknown as approval. Example using the bundled fixture and no credentials:

```sh
vitryc claim examples/dispatch.json --contract dispatch-v1 --at 2 --known 4 --gate
```

For a live check, provision `GH_TOKEN` via a trusted CI secret store with Actions **read** permission only for the selected repository. Do not put a token in command arguments, saved traces, generated artifacts or a PR-controlled script. Use a trusted reviewer environment with independently supplied expected values. Do not execute or check out untrusted changes with credentials available. The collector is separate from the HTTP server. There is no general URL or arbitrary repository discovery endpoint.

```sh
set -eu
umask 077
out=$(mktemp)
trap 'rm -f "$out"' EXIT
vitryc fetch-actions --repository "$EXPECTED_REPOSITORY" --head "$EXPECTED_HEAD" \
  --workflow "$EXPECTED_WORKFLOW_ID" --run-id "$EXPECTED_RUN_ID" \
  --attempt "$EXPECTED_ATTEMPT" > "$out"
unset GH_TOKEN
now=$(date +%s)
vitryc claim "$out" --contract ci-v1 --at "$now" --known "$now" --gate
```

One HTTPS GET, fixed `api.github.com`, no redirect following, 15-second socket timeout, response cap 2 MiB. The transient raw response is not printed or saved. Only the normalized trace is emitted. The attempt must match repository, SHA, workflow ID, run ID and attempt. Mismatch, network failure or an invalid response is a collection error, not an agent violation. A valid response with an unresolved conclusion stays unknown. The clock is the local observation time and GitHub's run creation time, **not** an independent execution timestamp. This does not prove suite scope, authorship or deployment. The normalized JSON itself is not signed and can be fabricated outside the collector. Keep trusted collection separate from general submissions. Only save to a journal with an explicit `ingest`; rechecking an existing run requires its complete prior history and a later observation. The connector is not a daemon or a webhook.

## Receive a bounded OpenTelemetry example

```sh
vitryc --project pilot serve --allow-otlp
# In a second terminal in the source folder:
curl -fsS http://127.0.0.1:8765/v1/traces -H 'Content-Type: application/json' \
  --data-binary @vitryc/studies/spans.json
vitryc --project pilot runs
```

This is a **local subset** of OTLP/HTTP JSON, not a general Collector replacement. Send 1–32 traces per request, plain or gzip JSON with Content-Length, ≤64 KiB on wire and after expansion, standard hex IDs, decimal-string nanoseconds and numeric status codes. The receiver records span IDs, technical status, start times and parent context links. Observation time is the receiver's clock in milliseconds. It drops bodies, attributes, names and prompts. A technically successful span does not verify an external effect.

Later batches can append new spans. Repeated identical normalized span IDs are idempotent. A conflicting normalized span or invalid record rejects the whole batch atomically. On a 503 due to a competing writer or the same observation tick, retry after a short delay. Check clock alignment if the exported span finishes in the future. Up to 256 event versions per graph and 64 KiB per stored compact document. No protobuf, gRPC, queue or automatic retries. Use the offline `otel` CLI for selecting a particular trace in a larger export.
