# Vitryc on macOS

## Product alpha 129 · recommended

Open **studio/assets/Tour.html** in the extracted product folder, or install uv and run `sh studio.sh start` for the full application. [Instructions, installation, recovery and checks](docs/Studio-129.md). Docker is **not required**. From a Git checkout first run `sh studio.sh build` with Node 22+ and npm.

## Earlier GraphQL and Compose lab only

These steps describe the **private lab**, not the minimal `vitryc-core-*.zip` candidate. For the latter, read its included README and use the local CLI without Docker. Do not upload either archive.

For Vitryc tool capture and the signed host test, see the [system guide](docs/Vitryc.md). The prebuilt Python wheel does not require Docker. The standard container covers offline simulation checks and the existing web workbench; the signed runtime example needs host OpenSSH.

1. Install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/) for your processor (Apple Silicon or Intel). Open Docker Desktop and wait for the engine to start. Use a recent release with Docker Compose v2.22+ or v5. The image uses the native Linux architecture; no NVIDIA runtime is needed.
2. In Finder double-click `Vitryc-129.zip` **once** if Safari hasn't already expanded it. Move the resulting folder somewhere you keep projects. Keep it separate from any earlier `vitryc` folder. There is no need to replace or delete anything.
3. Open Terminal, type `cd ` including the space, drag the new folder from Finder onto Terminal and press Return. If it is still in Downloads the command will look like `cd ~/Downloads/Vitryc-129`.
4. In that folder run:

```bash
docker compose version
docker compose up --build -d --wait
open http://127.0.0.1:8765/
```

The first build downloads the Python base image, Poetry and its dependencies. `docker compose ps` should show a healthy `lab`. Open [GraphQL docs](http://127.0.0.1:8765/graphql). Choose **Compare ticks** and press ⌘+Enter. The explorer runs locally and uses the same service as the dashboard. [Developer walkthrough](docs/Contracts-and-GraphQL.md). Try **Qwen replay** in the header to inspect the recovered PoC, or **Coding agents** to see the GX-55 trial. Use **Trace an agent chain** in the header for the original synthetic delegation, then **Simulate receiving D1**. Return to the main page for the cross-domain policies and generated lookup strategies. Stop with `docker compose down`. In **Explore history**, explicit saves persist in the Compose project’s SQLite volume across ordinary restarts and `docker compose down`. Do not use `down -v` if you need this data. Switching project folders can select a new volume: export bundles first. Other editors do not save. The source and reports stay on your Mac.

## Edit → test → repeat

Open [Investigations](http://127.0.0.1:8765/operations) to see journal status. [Operations runbook](docs/Operations.md) includes a disposable readiness and restore exercise. Back up your history before replacing a volume.

For a self-contained SDK run, use `docker compose run --rm -T --entrypoint python lab examples/quickstart.py`. Expect unknown → clear → violation. [Start a persistent project](docs/Developer-quickstart.md).

Open this folder in an editor. No need to enter a container to edit. The lab image copies the app and its virtual environment into `/app`. Development uses a separate build stage with Ruff and Poetry. The dev service mounts your `vitryc/`, `examples/` and `tests/` read-only and `reports/` writable. Don't install into a host `.venv` for this workflow.

```bash
# Terminal 1: foreground watch mode, instead of the background start above
docker compose down
docker compose up --build --watch
```

Save a change in `vitryc/web/index.html` or `vitryc/use_cases/payments/core.py`, wait for the rebuild and refresh the tab. Ctrl+C stops watch. For changes to Compose itself, restart the command. To test while working, open another Terminal in the same directory:

```bash
docker compose run --rm --build dev
docker compose run --rm dev poetry check --lock
docker compose run --rm dev ruff check vitryc tests run.py
docker compose run --rm dev vitryc reports --check
docker compose run --rm dev vitryc demo
```

Run `docker compose run --rm dev vitryc reports` **only** to intentionally refresh the checked-in report snapshots. Review the diff. Rebuild dev after changing dependencies, `run.py` or the Dockerfile. If you change Python dependencies, update `pyproject.toml` and regenerate `poetry.lock` together (Poetry 2.2.1). For a container-only lock refresh, build `dev` before editing the manifest and then run `docker compose run --rm -v "$PWD:/workspace" -w /workspace dev poetry lock`.

For a custom policy, duplicate `examples/transfer.json`, then use `docker compose run --rm -T lab evaluate - < my-policy.json`. Or paste it directly into the dashboard policy playground. For a payment case, duplicate `examples/A13.json` as `my-case.json` in the project folder. Change only fictional values. Pass it over standard input so it need not be copied into the image:

```bash
docker compose run --rm -T lab verify - < my-case.json
docker compose run --rm -T lab analyze - < my-case.json
docker compose run --rm -T lab plan - < my-case.json
```

## Keep a local history

The download is a source snapshot, not a Git clone. If you have Git and want a new local repository, run the following **only in the fresh extracted folder, before adding personal files**. Nothing is pushed.

```bash
git init -b sal/vitryc
git add -n .   # Inspect the source inventory first. Never add credentials or a database.
```

## Troubleshooting

- **Cannot connect to Docker:** open Docker Desktop; wait for `docker info` to work. `docker compose` is two words.
- **No configuration file:** `pwd` and `ls` should show `compose.yaml` in the current directory.
- **Port 8765 in use:** stop any earlier Vitryc lab from its own directory. `lsof -nP -iTCP:8765 -sTCP:LISTEN` identifies the app holding the port. Don't change only the host port: the dashboard also checks the Host and Origin headers.
- **403:** use exactly `http://127.0.0.1:8765/`. Do not open `index.html` from Finder.
- **Build or health failure:** run `docker compose logs --tail=100 lab`, then `docker compose up --build` in the foreground. Check downloads, local Docker file sharing and available disk space. No secrets or `.env` file are needed.
- **Old behavior:** rebuild the service, reload the tab and verify you are in the new folder. A `lab` command uses the last built image. `dev` reads your mounted source. Neither automatically updates the server on another computer.
