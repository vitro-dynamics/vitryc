# Vitryc

**What did the evidence support when the agent made its claim?** Vitryc checks structured records against a policy, shows how a later correction changes the finding, and lets a reviewer record the next step. It does not execute or approve actions.

Private alpha · Synthetic examples only · No model account or external database required.

In a Studio case, read **Action chain** from the bottom up. Select a node or use ↑/↓, Home and End. For policy playback, the second cutoff controls which revisions are visible. Curves show recorded dependencies; the straight line shows order. For captures, the order is span entry, not completion, and spans may overlap.

## Configuration and integrations

Edit **[vitryc.json](vitryc.json)** for Studio settings, enabled starters, policy thresholds, GitHub selection, JSON mapping and capture labels. [Configuration guide](docs/configuration.md) · [Integration guide](docs/integrations.md). Keep credentials out of this file.

From the project root with Python 3.12, Poetry 2.2.1, Make and Node 22+:

```sh
make setup-integrations  # Studio + optional MCP, LangChain and LangGraph
make config              # validate the settings before starting
make check-integrations  # check two local fixtures; no GitHub account needed
make start               # open the printed URL, then select Connect
```

| Integration | Start here |
| --- | --- |
| [MCP](docs/mcp.md) | Read-only stdio server with three verification tools |
| [LangChain and LangGraph](docs/langchain.md) | Capture model, tool and graph execution through callbacks |
| [GitHub Actions](examples/evidence/github-review.yml) | Check one independently selected workflow attempt |
| [Generic JSON](examples/evidence/events.json) | Adapt event records for CLI and Studio |
| [GraphQL over HTTP](docs/graphql.md) | Query projects and cases, submit captures and policy playbacks |

## Choose your first run

### 1. Explore without installing

In the download, **open [Vitryc.html](Vitryc.html)** in a browser. Select **Open the example** on Overview. In *Processor correction*, the refund is for $42.00. At T12 the processor agrees; at T15 the processor corrects its record to $24.00. The finding changes from **Clear** to **Violation** even though the action at T10 has not changed. This tour is read-only. In a Git checkout, run `make setup tour` to build it.

### 2. Use the Python SDK offline

From the extracted folder, use Python 3.12. The private wheel needs no network or third-party runtime dependencies. Do not install a similarly named public package.

```sh
python3.12 -m venv .sdk
.sdk/bin/python -m pip install --no-index --no-deps dist/*.whl
.sdk/bin/python -m examples.workflows
```

Or, from a checkout with Poetry 2.2.1 and Make, run `make setup-core demo`. No Node or PostgreSQL required. The demo reads synthetic SQLite, CI, ZIP and CSV records, reopens each saved case and prints:

| Case | Expected findings | What changed |
| --- | --- | --- |
| Support | T10 unknown → T12 clear → T15 violation | A processor corrected the refund. |
| Coding | T20 unknown → T25 violation | CI passed, but the inspected artifact was not the approved build. |
| Finance | T10 clear → T11 violation | The corrected amount is one cent above the limit. |

Try the same refund in your Python environment without writing a project or journal:

```python
from vitryc import Vitryc

client, policy, trace = Vitryc.starter()
for cutoff in (10, 12, 15):
    finding = client.verify(trace, contract=policy, at=10, known=cutoff)
    print(cutoff, finding["status"])
```

### 3. Review and save a case

For Studio on macOS or Linux use Python 3.12, Poetry 2.2.1, Make and Node 22+ with npm. First setup downloads dependencies. Run from the root, not inside `.sdk`.

```sh
make setup
make start
```

1. Open the printed loopback URL. Paste the owner token from your private terminal. Never share that token or forward the port.
2. Open **Processor correction**, select T12 and T15, write a note, choose **Escalate** and **Save and escalate**. This changes the review outcome, not the underlying finding.
3. Stop with Ctrl+C, wait for shutdown, then run `make start` again. Check that the note survived. Studio data is local and not encrypted.
4. Try **Import → Policy playback → Choose file** with any of the three JSON files in `demo/`. To regenerate them, run `poetry run python -m examples.workflows --export new-demo` with a new directory.

[Connect an app](docs/integrations.md) · [Run a private pilot](docs/pilot.md) · [Engineering and release assessment](docs/readiness.md)

## One product, two entry points

The **engine** evaluates evidence. Use it directly from Python or the `vitryc` CLI.
**Studio** is the local review interface built on that engine. The SDK never imports
Studio, PostgreSQL or the research lab.

```text
src/
  engine/     Rules, decisions, replay, Python SDK and CLI
  studio/     Local API, React client and offline tour
tests/
  engine/     SDK, journal, authorization and observation
  studio/     HTTP, storage and recovery
examples/     Quickstart, evidence, review and evaluation
portable/     Independent verification tools
release/      Source inventories, packaging and release checks
lab/          Experiments and frozen results (Git checkout only)
```

After `make setup`, try `poetry run vitryc --help`. The source directory is named
`engine`; the public Python import remains `from vitryc import Vitryc`.

| To work on | Start here | Test |
| --- | --- | --- |
| Python client, tasks and scoring | `src/engine/sdk/` | `make test-core` |
| CLI commands | `src/engine/commands/` | `make test-core` |
| Decisions and review | `src/engine/rules/`, `src/engine/review/` | `make test-core` |
| HTTP, database, recovery | `src/studio/api/` | `make test-studio` |
| Browser workspace | `src/studio/web/src/` | `make test-web` |

`make test` runs all three. `make core` builds the SDK wheel; `make web` compiles
the browser client. `make tour` writes `src/studio/assets/Tour.html`.

Read [Contributing](CONTRIBUTING.md) for build details and [Security](SECURITY.md)
before handling real evidence. The preview is private, not an open-source release.

## Docker targets

```sh
docker compose build core                      # SDK CLI, no Node or database
docker compose build web                       # TypeScript build only
docker compose run --rm --build test-studio    # isolated database + API checks
docker compose run --rm --build studio         # persistent workspace, foreground
```

`test-core` and `test-web` work the same way. Studio uses a private Unix socket for PostgreSQL and host networking for its loopback-only HTTP listener at `127.0.0.1:8129`. Docker Desktop requires host networking enabled and amd64 emulation on Apple Silicon (Linux pgserver wheel). Prefer native Poetry on Mac. Docker keeps its own data in the `workspace` volume; `docker compose down -v` would delete it.

## Native backup

Stop Studio first. Keep the data at `~/.local/share/vitryc-studio` and any backups private. Backups include access credentials. Use new directories, on local disk, outside this repository:

```sh
sh studio.sh backup "$HOME/vitryc-backup"
sh studio.sh --home "$HOME/vitryc-restored" restore "$HOME/vitryc-backup"
sh studio.sh --home "$HOME/vitryc-restored" doctor
```

Private evaluation only. Not for publication or redistribution.
