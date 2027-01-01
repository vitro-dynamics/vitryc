# Vitryc Unified GraphQL API

Studio exposes all project-scoped reads, mutations, and real-time subscriptions over a single bounded GraphQL endpoint with embedded SDL documentation:

- **Operations (Query, Mutation, Subscription over SSE):** `POST /api/projects/{project-uuid}/graphql`
- **Modern GraphiQL Explorer (Pothos + GraphQL Yoga TS Server, `src/studio/server/`):** `GET /api/projects/{project-uuid}/graphql` (`Accept: text/html`)
- **Embedded Documented Schema (SDL):** `GET /api/projects/{project-uuid}/graphql/schema`

Every query, mutation, subscription, and SDL request requires `Authorization: Bearer <token>` (timing-safe verified) and is role-checked server-side (`owner`, `reviewer`, `writer`, `viewer`).

---

## Real-Time Subscriptions (GraphQL over SSE · Zero Polling)

Studio pushes project revisions and fork/review mutations immediately via **GraphQL-over-SSE** (`Accept: text/event-stream`):

```graphql
subscription {
  projectEvents {
    revision
    type
    project
  }
}
```

```sh
curl -N -X POST http://127.0.0.1:8129/api/projects/<PROJECT_ID>/graphql \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"query":"subscription { projectEvents { revision type project } }"}'
```

Each event arrives as a standard `event: next` frame (`data: {"data":{"projectEvents":{"revision":2,"type":"run.forked","project":"..."}}}`) with periodic `: keepalive` heartbeats and `event: complete` on graceful shutdown.

---

## Core Queries & Mutations

### Inspect Runs & Spans
```graphql
query {
  runs { id name mode status decisionJson evidence_status latency_ms span_count }
}
```

### Guarded Fork & Replay (`allowSideEffects: false` by default)
```graphql
mutation Fork($runId: ID!, $input: ForkRunInput!) {
  forkRun(runId: $runId, input: $input) {
    run { id mode parent_run_id status decisionJson evidence_status spans { seq name effect status overridden } }
    comparison { mode replayed_steps diverged_steps summaryJson }
  }
}
```

### Causal Bisect & Drift-Gated Model Matrix
```graphql
mutation Bisect($id: ID!, $edits: [CandidateEdit!]!, $at: Int!, $known: Int!) {
  localize(runId: $id, candidates: $edits, at: $at, known: $known) {
    status reason candidates { seq name status reason trials { round condition run excluded } }
  }
}
```

### Two-Stage Attribution & Ranked-Context Audits (Clear or Violation)
```graphql
# Zero-runner phase breakdown, Stage 1->2 attribution atoms, and ready-to-apply presets
query Audit($id: ID!) {
  auditRun(runId: $id)
}

# Live write-locked Stage 2 attribution + optional degree-2 Walsh/Banzhaf pairs (0 live writes)
mutation Attribute($id: ID!, $interactions: Boolean) {
  attributeRun(runId: $id, interactions: $interactions)
}

# Live write-locked ranked-context susceptibility audit (order control, top-1 demote, mirrored swap)
mutation ContextAudit($id: ID!, $spanId: ID) {
  runContextAudit(runId: $id, spanId: $spanId)
}

# Live write-locked ToolRobustBench stage-wise fault audit (missing field, empty payload, schema drift)
mutation ToolFaultAudit($id: ID!, $spanId: ID) {
  runToolRobustnessAudit(runId: $id, spanId: $spanId)
}
```

### Zero-Egress Offline Proof Receipt
```graphql
mutation Issue($id: ID!, $branches: [ID!]!, $at: Int!, $known: Int!) {
  issueReceipt(runId: $id, branches: $branches, at: $at, known: $known) { canonical pin }
}
```

## Security Bounds
- Maximum request body: 256 KB; max query size: 8 KB; max AST depth: 5; max tokens: 512.
- Fragment expansion, duplicate field aliasing, and `__schema` introspection are rejected before execution (use `GET /graphql/schema` for documented SDL).
- Internal resolver errors are scrubbed before returning HTTP responses.
