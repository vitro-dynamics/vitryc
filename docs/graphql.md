# Vitryc GraphQL API Reference

Vitryc Studio exposes all project reads, writes, and live event streams through one Pothos + GraphQL Yoga endpoint (`src/studio/server/src/schema/`).

- **Endpoint (Query, Mutation, SSE Subscription):** `POST /api/projects/{project}/graphql`
- **Interactive Explorer (GraphiQL):** `GET /api/projects/{project}/graphql` (`Accept: text/html`)
- **Full Schema SDL:** `GET /api/projects/{project}/graphql/schema`

## Authentication & Scoping

Send a Better Auth session cookie or a scoped API key generated in Studio (`Connect -> Auth & API Keys`):

```sh
curl -sS -X POST https://studio.vitryc.app/api/projects/default/graphql \
  -H "Authorization: Bearer vitryc_..." \
  -H "Content-Type: application/json" \
  -d '{"query":"{ viewer { email role activeOrganizationSlug } }"}'
```

- Every query and mutation is scoped to the authenticated organization.
- Destructive run operations (`deleteRun`, `deleteForks`, `pruneExpiredRuns`) require `owner` or `reviewer` role.
- In local Docker mode (`VITRYC_LOCAL_MODE=1`), loopback requests (`127.0.0.1`) bootstrap without a login wall. In Cloud Studio (`VITRYC_LOCAL_MODE=0`), every request requires a valid session or `vitryc_` key.

---

## 1. Runs, Forks & Counterfactual Audits (`schema/runs.ts`)

| Operation | Kind | Purpose |
| :--- | :--- | :--- |
| `runs` | Query | List recorded runs and guarded forks for the active organization. |
| `run(id)` | Query | Fetch one run with all recorded spans, inputs, outputs, and `recordReview`. |
| `compareRuns(original, experiment)` | Query | Phase-aligned Needleman-Wunsch diff (`summaryJson`, `stepsJson`, behavioral shifts). |
| `suggestFixes(runId, limit)` | Query | Rank suspect upstream spans and candidate counterfactual overrides. |
| `auditRun(runId)` | Query | Zero-runner audit report (semantic phases, Stage 1->2 attribution, ready-to-apply presets). |
| `contracts` / `domains` | Query | List registered business-rule contracts and all 10 domain playbooks. |
| `forkRun(runId, input)` | Mutation | Replay from `fromSpan` with `overridesJson` and `allowSideEffects: false` by default (`0 live writes`). |
| `autoLocalize(runId, maxCandidates)` | Mutation | Rank suspects and run write-locked forks automatically to confirm the fixing span. |
| `attributeRun(runId, interactions)` | Mutation | Run Stage 2 atomic ablation + optional degree-2 Walsh/Banzhaf pairwise interactions (`0 live writes`). |
| `runContextAudit(runId, spanId)` | Mutation | Run ranked-context order/demotion/mirrored susceptibility audit (`0 live writes`). |
| `runToolRobustnessAudit(runId, spanId)` | Mutation | Run ToolRobustBench fault audit (missing field, empty payload, schema drift; `0 live writes`). |
| `deleteRun` / `deleteForks` / `pruneExpiredRuns` | Mutation | Clean up single runs, child forks, or runs past retention (`owner` / `reviewer` only). |

```graphql
query InspectAndAudit($id: ID!) {
  run(id: $id) {
    id name mode status decisionJson evidence_status started_at latency_ms
    spans { seq id name kind effect status model overridden outputJson }
  }
  auditRun(runId: $id)
}

mutation ForkAndAttribute($runId: ID!, $input: ForkRunInput!) {
  forkRun(runId: $runId, input: $input) {
    run { id status decisionJson evidence_status }
    comparison { replayed_steps diverged_steps summaryJson }
  }
  attributeRun(runId: $runId, interactions: true)
  runToolRobustnessAudit(runId: $runId)
}
```

---

## 2. Organizations, Projects, Auth & Storage (`schema/org.ts`)

| Operation | Kind | Purpose |
| :--- | :--- | :--- |
| `viewer` | Query | Current user, role, `localFirst` flag, and organization memberships. |
| `organizationTeam(organization)` | Query | Active members, role capabilities, and pending invitations. |
| `orgProjects` | Query | Projects managed under the active organization control plane. |
| `apiKeys` | Query | Active scoped `vitryc_` API keys (secrets are hashed at rest). |
| `databaseStatus` / `electricStatus` | Query | Storage backend (`postgres` or `sqlite`), redacted host, run count, and Electric Sync tables. |
| `createOrganization` / `setActiveOrganization` | Mutation | Create or switch the active Better Auth organization. |
| `inviteOrganizationMember` / `updateOrganizationMemberRole` / `removeOrganizationMember` | Mutation | Manage organization members and RBAC roles (`owner`, `admin`, `member`). |
| `createApiKey` / `revokeApiKey` | Mutation | Issue a scoped `vitryc_` key (returned once) or revoke an existing key. |
| `createProject` / `deleteProject` | Mutation | Add or remove projects under the active organization. |
| `testDatabaseConnection(dsn)` | Mutation | Run a read-only `SELECT 1` and `wal_level` check against a Postgres URL without saving it. |

---

## 3. Alerts, Sentry & Verification Sign-Off (`schema/alerts.ts`)

| Operation | Kind | Purpose |
| :--- | :--- | :--- |
| `alertSettings` | Query | Project email, webhook, Sentry DSN, and browser push alert configuration. |
| `verificationAssignments(targetType, targetId)` | Query | List teammate review assignments for a case or execution run. |
| `updateAlertSettings(...)` | Mutation | Save Resend email recipients, Slack/Discord webhook URL, Sentry DSN, and trigger flags. |
| `sendTestAlert` | Mutation | Dispatch a test alert across configured email, webhook, and Sentry channels. |
| `assignVerification(...)` | Mutation | Assign a case or run to a teammate for independent verification sign-off. |
| `updateVerificationStatus(assignmentId, status, note)` | Mutation | Mark an assignment `pending`, `verified`, or `rejected`. |

---

## 4. CI Reporting, Neural Lab & SSE Subscriptions (`schema/ci_neural.ts`)

| Operation | Kind | Purpose |
| :--- | :--- | :--- |
| `githubAppStatus` | Query | `vitryc[bot]` GitHub App configuration and install URL. |
| `reportCiCheck(recordJson)` | Mutation | Publish a `vitryc[bot]` GitHub Check Run and PR comment, ingest CI spans into Studio, and alert on failure. |
| `openWeightStatus` | Query | Hugging Face Inference Router readiness and supported open-weight providers. |
| `runOpenWeightProbe(...)` | Mutation | Run a server-side clean vs. corrupted probe and layer recovery sweep against Hugging Face or vLLM. |
| `projectEvents` | Subscription | Real-time GraphQL-over-SSE stream (`Accept: text/event-stream`) with zero polling. |

```sh
curl -N -X POST https://studio.vitryc.app/api/projects/default/graphql \
  -H "Authorization: Bearer vitryc_..." \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"query":"subscription { projectEvents { revision type project } }"}'
```

Each event arrives as a standard SSE frame (`event: next`, `data: {"data":{"projectEvents":{"revision":2,"type":"run.forked","project":"default"}}}`) with periodic `: keepalive` heartbeats.

---

## Security Bounds

- Request size cap: 256 KB body, 8 KB query text, max AST depth 5, max 512 tokens.
- Fragment expansion, duplicate field aliasing, and `__schema` introspection are rejected before execution (use `GET /graphql/schema` for SDL).
- Internal resolver errors are scrubbed before returning HTTP responses.
