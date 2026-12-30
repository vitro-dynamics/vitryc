# Run a private Vitryc pilot

This is the single-machine path for an authorized checkout, **not a public release**. It runs the Studio UI and API, the verification engine and local SQLite storage in one non-root container. It needs no Vitryc account, hosted model, Postgres or Electric. Building requires access to the base images and package registries. Use Docker with Compose v2 supporting `up --wait`, Git and Make. Use only synthetic or approved, minimized data.

## Start and stop

Use a trusted checkout and a private terminal. Port 8129 must be free; stop the development stack first if it is running there. The private stack is separate from `make up` and `make try`.

```sh
make self-host
make self-host-token
```

Open `http://127.0.0.1:8129` and paste the owner token. Keep it out of chat, logs and shell history. The service does not print it on startup. Do not share owner access. The workspace starts without seeded examples. Try **Import → Captured run** using a [metadata-only export](integrations.md#1-record-a-run-without-sending-it), or import a CI observation as below.

For a remote machine you administer, run the commands there and forward the same loopback port from your laptop:

```sh
ssh -N -L 127.0.0.1:8129:127.0.0.1:8129 user@your-private-host
```

Use the same exact loopback URL. Don't publish Studio on a public interface. The service checks Host and Origin and is not configured as a multi-tenant hosted service. A machine administrator or anyone with Docker access can read the volume, including owner credentials.

```sh
make self-host-stop  # containers removed; named volume retained
make self-host       # reopens the same data
```

The `vitryc-private` Compose project stores `/data/workspace` (profile and review database), `/data/runs.sqlite3` (executions), and `/data/reviews` (per-run evidence) together in volume `state`. Never use `down -v` to upgrade. Before updating or migrating, stop all writers and take a protected snapshot of the **entire** volume, including sidecars and permissions. Rehearse restoring to a fresh isolated instance. The Studio workspace-only backup command is not a backup of the whole volume. No automatic upgrades, managed backups, high availability or tenant isolation are promised.

## Private AI and agent forks

For a **real local model**, install the host dependencies and run
`make pilot-ai CHECKPOINT=/absolute/path/to/local-chat-model` as described in
[the platform guide](platform.md). Six synthetic tasks run in the container;
the weights stay on the host. The resulting traces can be inspected, but this
does not register an agent for live re-execution. For an editable end-to-end
fork, use the separate [release exercise](../README.md#debug-a-bad-release-recommendation).
For an agent you own, [register its runner](../README.md#reopen-a-local-agent).
The separate Neural Lab kit is under `dist/neural-lab/` in the evaluation ZIP.

## First investigation without a GitHub account

From the extracted kit or checkout run `make pilot-example`. This explicitly
adds a fictional CI observation to the private instance. In **DevTools → Refresh**,
open `CI pair/aaaaaaaaaaaa/complete`. Inspect **GitHub Actions observation**.
The push passed, the pull request failed and the proposal `passed` was
contradicted. The command expects this contradiction. No GitHub call is made.
Stop the stack, reopen it and check that the observation and receipt persist.

## Use our own PR as the first internal integration

From a reviewed Git checkout, use [`make review-pr`](ci-validation.md) to check
both push and pull request outcomes for HEAD without looking up run IDs. The
source ZIP has no Git history. Use the single-attempt workflow below when you
need to nominate one run instead of relying on a complete pair.

**Question:** did one nominated attempt of the Vitryc verification workflow succeed for this exact checked-out commit? Do not run commands or Makefiles from untrusted changes with credentials. Use a reviewed checkout; for untrusted work use a separate protected reviewer and an independently selected SHA as described in [GitHub Actions](integrations.md#github-actions).

With the private stack running, use a host GitHub CLI login with read access to Actions. Get the run ID from the workflow link, not a job ID, and confirm the attempt number. These IDs apply to `vitro-dynamics/vitryc`; a fork must select its own repository and workflow ID. The host must be on the approved revision; an old result cannot clear the next commit.

```sh
git rev-parse HEAD
make verify-head RUN_ID=52679552997 ATTEMPT=1
```

That example is a historical result for `906e7114059d59e31692745c1c6819fe3cdc406b`. On any other revision expect **unknown** and a nonzero Make exit. To review a new change, substitute its run and attempt. Refresh **DevTools** and open the new `CI/<short SHA>/<run>/<attempt>` recording. A second import is a new observation, not an overwrite.

The host uses `gh api` to read the exact attempt and passes only repository, head, workflow, run, attempt, creation time, status and conclusion over stdin. No GitHub credential, raw log, code or artifact goes to the container. Vitryc checks those identifiers against the operator selection, records the assertion `passed` and checks the conclusion against `success`. A completed failure contradicts the assertion; missing, cancelled, inconclusive or mismatched evidence cannot support it. Fetch errors stop before import. Studio recomputes the receipt from local inputs. This is an operator-trusted observation, **not** a GitHub-signed statement. It does not verify individual jobs, deployment, working-tree edits or the identity of an agent.

## Before making it mandatory

Start in read-only review mode. Keep existing checks and human merge decisions. Have three unfamiliar developers install, investigate a mismatch and recover the case after a restart without coaching. Compare the next 30 consecutive closed cases against current GitHub/SQL review, including missing evidence. Measure time and false clearances, not just activity. Require no unsupported clearances, no accuracy loss and at least 25% less median investigation time before expanding the pilot. A successful pilot is not production authorization.
