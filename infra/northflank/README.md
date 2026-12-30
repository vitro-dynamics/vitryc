# infra/northflank

Northflank project and service manifests for `vitryc` (region `us-central`, team account shared with `vitro` and `sede`).

| File | Object |
| --- | --- |
| `project.json` | Project `vitryc` in `us-central` |
| `vitryc-studio.json` | Hosted team Studio service (`VITRYC_LOCAL_MODE=0`, strict auth) |
| `vitryc-runner.json` | Internal-only runner service (`public: false`) for isolated replay & stress workloads |

## Auth Mode Boundary

- **Local developer workflow (`make up`, `make try`, `make studio-sqlite`):** Runs in local-first mode by default (`studio.local_first: true` in `vitryc.json`), opening Studio directly on loopback without manual token copy-pasting.
- **Hosted Northflank / VPC deployments:** Explicitly sets `VITRYC_LOCAL_MODE=0` and `VITRYC_HIDE_OWNER_TOKEN=1` so Better Auth sessions (`organization` + `apiKey` plugins) or scoped tokens are strictly enforced.

## Provisioning

Secrets (`BETTER_AUTH_SECRET`, `VITRYC_STUDIO_DSN`, `NORTHFLANK_TOKEN`) are supplied from Northflank secret groups or local Keychain (`sede-northflank-token`), never committed to git.

```bash
northflank create project --file infra/northflank/project.json
northflank list projects
```
