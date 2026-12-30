# Vitryc Quickstart & Self-Hosting

Run Vitryc locally with zero cloud account, zero prompt egress, and zero core Python dependencies.

---

## 1. One-Command Instant Studio (`vitryc dev`)

From the checkout with Studio dependencies installed (`make setup`):

```sh
vitryc dev
```

This seeds a local SQLite trace store with the guided `release-check` agent, registers its runner, prints your Studio URL (`http://127.0.0.1:8129`), GraphQL endpoint, and copy-paste MCP command (`vitryc mcp --db ...`), and launches DevTools immediately.

## 2. Docker Compose Stacks (No Host Python/Node Required)

| Command | Stack | Best For |
| :--- | :--- | :--- |
| `make try` | Editable `release-check` agent + Studio (`:8130`) | First 60-second hands-on walkthrough |
| `make up` | **PostgreSQL 17** (`wal_level=logical`) + **Electric SQL** + **Studio** (`:8129`) | Full reactive sync & team VPC deployment |
| `make self-host` | Hardened, non-root single-node SQLite Studio (`:8129`) | Private single-machine evaluation |
| `make logs` | Tail Studio logs and view the local owner token | Grabbing your bearer token |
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
