-- Vitryc DevTools unified Postgres schema for Electric Sync (https://electric.ax/)
-- Separates private credentials (studio_private) from Electric-synced tables (vitryc_sync).
-- Always front Electric Shapes with an authenticated proxy enforcing project membership.

CREATE SCHEMA IF NOT EXISTS vitryc_sync;
REVOKE ALL ON SCHEMA vitryc_sync FROM PUBLIC;

CREATE TABLE IF NOT EXISTS vitryc_sync.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS vitryc_sync.runs (
    id text PRIMARY KEY,
    project_id uuid NOT NULL,
    organization_id text NOT NULL DEFAULT 'default',
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 512),
    mode text NOT NULL DEFAULT 'recorded',
    status text NOT NULL CHECK (status IN ('running', 'ok', 'error', 'blocked')),
    parent_run_id text REFERENCES vitryc_sync.runs(id),
    forked_from_span_id text,
    overrides_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    evidence_status text CHECK (evidence_status IS NULL OR evidence_status IN ('clear', 'unknown', 'violation')),
    evidence_json jsonb,
    metadata_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    decision_json jsonb,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    latency_ms double precision NOT NULL DEFAULT 0,
    input_tokens bigint NOT NULL DEFAULT 0,
    output_tokens bigint NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS vitryc_sync.spans (
    id text PRIMARY KEY,
    project_id uuid NOT NULL,
    organization_id text NOT NULL DEFAULT 'default',
    run_id text NOT NULL REFERENCES vitryc_sync.runs(id) ON DELETE CASCADE,
    seq integer NOT NULL CHECK (seq >= 0),
    parent_id text,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 512),
    kind text NOT NULL CHECK (kind IN ('agent', 'model', 'tool', 'retrieval', 'evidence', 'custom')),
    effect text NOT NULL DEFAULT 'read' CHECK (effect IN ('read', 'write', 'external', 'unknown')),
    status text NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'error', 'blocked', 'replayed')),
    model text,
    input_json jsonb,
    output_json jsonb,
    context_json jsonb,
    error text,
    input_tokens bigint NOT NULL DEFAULT 0,
    output_tokens bigint NOT NULL DEFAULT 0,
    latency_ms double precision NOT NULL DEFAULT 0,
    replayed_from_span_id text,
    overridden boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (run_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_vitryc_runs_project ON vitryc_sync.runs(project_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vitryc_runs_org ON vitryc_sync.runs(organization_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vitryc_spans_run ON vitryc_sync.spans(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_vitryc_spans_org ON vitryc_sync.spans(organization_id, run_id);

ALTER TABLE vitryc_sync.runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.spans ENABLE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.runs FORCE ROW LEVEL SECURITY;
ALTER TABLE vitryc_sync.spans FORCE ROW LEVEL SECURITY;

INSERT INTO vitryc_sync.schema_migrations(version) VALUES (1), (2), (3) ON CONFLICT DO NOTHING;
