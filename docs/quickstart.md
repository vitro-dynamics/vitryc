# Vitryc Quickstart & Self-Hosting

The local demos need no cloud account. The Python core has no runtime dependencies. Hosted model calls, external tools and configured collectors can send data off-device.

---

## 1. One-Command Instant Studio (`.venv/bin/vitryc dev`)

From the checkout with Studio dependencies installed (`make setup`):

```sh
.venv/bin/vitryc dev
```

Open the local URL printed by the command. Use `--port 0` to pick a free port. With an empty SQLite store, Studio seeds the guided `release-check` agent and registers an editable copy. [Fork and recheck the stale registry read](../README.md#first-investigation). Restarting with a populated database reopens its traces and creates a new editable copy. Keep edits you want to reuse. The MCP command requires the optional integration dependencies.

For the refund investigation in the films, use `.venv/bin/vitryc studio --db .vitryc/walkthrough.sqlite3` with a new database. The walkthrough and field guide show **Neural Lab → Results**, including the failed transfer controls. These are saved checkpoint measurements. The separate **Simulations** section does not run a model. See [the current guide](../src/neural/README.md).

## 2. Docker Compose Stacks (No Host Python/Node Required)

| Command | Stack | Best For |
| :--- | :--- | :--- |
| `make try` | Editable `release-check` agent + Studio (`:8130`) | First 60-second hands-on walkthrough |
| `make up` | **PostgreSQL 17** (`wal_level=logical`) + **Electric SQL** + **Studio** (`:8129`) | Full reactive sync & team VPC deployment |
| `make self-host` | Hardened, non-root single-node SQLite Studio (`:8129`) | Private single-machine evaluation |
| `make logs` | Tail the development stack logs | Troubleshooting startup |
| `make self-host-token` | Print the owner token in a private terminal | Single-node `make self-host` auth |
| `make down` | Stop all containers | Clean teardown |

## 3. Configuration (`vitryc.json`)

Operator-owned settings live in `vitryc.json` (or `VITRYC_CONFIG`):
- `starters`: Allowed built-in verification starters (`refund-dispute`, `publish`, `payment-review`, `cold-chain`).
- `policies`: Optional threshold overrides per starter.
- `github`: Repository & workflow selectors for CI evidence verification (`vitryc check-actions`).

Validate your config without printing secrets:

```sh
vitryc config --config vitryc.json
```

## 4. PostgreSQL 17 + Electric SQL Sync

`compose.yaml` provisions PostgreSQL 17 with `wal_level=logical` and `electricsql/electric:latest`. Studio acts as the authenticated shape proxy (`/api/projects/{id}/electric`) so clients never connect directly to Postgres or Electric without project-scoped role enforcement, while real-time UI invalidation streams over **GraphQL Subscriptions (SSE)** with zero polling.
