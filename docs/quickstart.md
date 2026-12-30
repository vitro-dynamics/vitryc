# Vitryc Quickstart & Self-Hosting

The local demos need no cloud account. The Python core has no runtime dependencies. Hosted model calls, external tools and configured collectors can send data off-device.

---

## 1. Docker-First Local Studio (No Host Python or `.venv` Required)

All local Python, Studio, PostgreSQL 17, and Electric SQL services run inside Docker:

```sh
make try              # Guided editable release-check exercise on http://127.0.0.1:8130
make up               # Full PostgreSQL 17 + Electric SQL + Studio stack on http://127.0.0.1:8129
make studio-sqlite    # Standalone SQLite Studio in Docker (no Postgres/Electric)
```

Open the local URL printed by the command and keep the owner token private. With an empty store, `make try` seeds the guided `release-check` agent and mounts an editable copy read-only into the container. [Fork and recheck the stale registry read](../README.md#first-investigation).

For the refund investigation in the films, run `make studio-sqlite` (or `make up`) and open **DevTools → refund-investigation-agent**. The walkthrough and field guide also show **Neural Lab → Results**, including the failed transfer controls (saved checkpoint measurements; **Simulations** does not run a model). See [the current guide](../src/neural/README.md).

## 2. Docker Compose Commands

| Command | Stack | Best For |
| :--- | :--- | :--- |
| `make try` | Editable `release-check` agent + Studio (`:8130`) | First 60-second hands-on walkthrough |
| `make up` | **PostgreSQL 17** (`wal_level=logical`) + **Electric SQL** + **Studio** (`:8129`) | Full reactive sync & team VPC deployment |
| `make studio-sqlite` | Standalone SQLite Studio in Docker (`:8129`) | Local Studio without Postgres/Electric |
| `make self-host` | Hardened, non-root single-node SQLite Studio (`:8129`) | Private single-machine evaluation |
| `make py CMD="..."` | Run any Python module or `vitryc` CLI command in Docker | Running scripts, workflows, and checks without host Python |
| `make shell` | Interactive bash shell inside the Python container | Ad-hoc container debugging |
| `make logs` | Tail the development stack logs | Viewing owner token & startup logs |
| `make self-host-token` | Print the owner token in a private terminal | Single-node `make self-host` auth |
| `make down` | Stop all containers | Clean teardown |

## 3. Configuration (`vitryc.json`)

Operator-owned settings live in `vitryc.json` (or `VITRYC_CONFIG`):
- `starters`: Allowed built-in verification starters (`refund-dispute`, `publish`, `payment-review`, `cold-chain`).
- `policies`: Optional threshold overrides per starter.
- `github`: Repository & workflow selectors for CI evidence verification (`vitryc check-actions`).

Validate your config without printing secrets:

```sh
make config           # or: make py CMD="-m vitryc.commands.cli config --config vitryc.json"
```

## 4. PostgreSQL 17 + Electric SQL Sync

`compose.yaml` provisions PostgreSQL 17 with `wal_level=logical` and `electricsql/electric:latest`. Studio acts as the authenticated shape proxy (`/api/projects/{id}/electric`) so clients never connect directly to Postgres or Electric without project-scoped role enforcement, while real-time UI invalidation streams over **GraphQL Subscriptions (SSE)** with zero polling.
