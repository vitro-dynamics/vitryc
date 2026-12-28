-- Owner-installed into a trusted UTF-8 database. Only revisions is a sync surface.
CREATE SCHEMA IF NOT EXISTS studio_private;
CREATE SCHEMA IF NOT EXISTS studio_sync;
REVOKE ALL ON SCHEMA studio_private, studio_sync FROM PUBLIC;

CREATE TABLE IF NOT EXISTS studio_private.projects (
    id uuid PRIMARY KEY,
    organization text NOT NULL CHECK (length(organization) BETWEEN 1 AND 128),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 128),
    UNIQUE (organization, name)
);

CREATE TABLE IF NOT EXISTS studio_sync.revisions (
    project_id uuid PRIMARY KEY REFERENCES studio_private.projects,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0)
);

-- Keep authors of historical events even when their last membership is revoked.
CREATE TABLE IF NOT EXISTS studio_private.principals (
    id uuid PRIMARY KEY,
    actor text NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
    token_hash bytea UNIQUE CHECK (octet_length(token_hash) = 32),
    UNIQUE (id, actor)
);

CREATE TABLE IF NOT EXISTS studio_private.memberships (
    project_id uuid REFERENCES studio_private.projects,
    principal_id uuid NOT NULL,
    actor text NOT NULL,
    role text NOT NULL CHECK (role IN ('owner', 'reviewer', 'viewer', 'writer')),
    PRIMARY KEY (project_id, actor),
    FOREIGN KEY (principal_id, actor) REFERENCES studio_private.principals(id, actor),
    UNIQUE (principal_id, project_id)
);

-- Preserve canonical JSON verbatim (jsonb can change numeric/Unicode representation).
CREATE TABLE IF NOT EXISTS studio_private.cases (
    project_id uuid REFERENCES studio_private.projects,
    id uuid,
    title text NOT NULL CHECK (length(title) BETWEEN 1 AND 512),
    source text NOT NULL CHECK (length(source) BETWEEN 1 AND 128),
    run text NOT NULL CHECK (length(run) BETWEEN 1 AND 512),
    kind text NOT NULL,
    status text NOT NULL,
    document text NOT NULL CHECK (octet_length(document) BETWEEN 1 AND 4194304),
    pin text NOT NULL CHECK (pin = encode(sha256(convert_to(document, 'UTF8')), 'hex')),
    PRIMARY KEY (project_id, id),
    UNIQUE (project_id, run),
    UNIQUE (project_id, id, pin, kind),
    CHECK ((kind = 'capture' AND status IN ('ok', 'error')) OR
           (kind = 'playback' AND status IN ('clear', 'unknown', 'violation')))
);

-- One append-only timeline: version zero is ingestion, positive versions are notes.
CREATE TABLE IF NOT EXISTS studio_private.events (
    project_id uuid,
    revision bigint CHECK (revision > 0),
    principal_id uuid NOT NULL REFERENCES studio_private.principals,
    case_id uuid NOT NULL,
    pin text NOT NULL,
    kind text NOT NULL,
    version integer NOT NULL CHECK (version BETWEEN 0 AND 250),
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    submission uuid,
    disposition text NOT NULL CHECK (disposition IN ('open', 'escalate', 'resolved')),
    note text,
    before bigint,
    after bigint,
    PRIMARY KEY (project_id, revision),
    FOREIGN KEY (project_id, case_id, pin, kind)
        REFERENCES studio_private.cases(project_id, id, pin, kind),
    UNIQUE (project_id, case_id, version),
    UNIQUE (project_id, submission),
    CHECK ((version = 0 AND submission IS NULL AND disposition = 'open' AND note IS NULL
            AND before IS NULL AND after IS NULL) OR
           (version > 0 AND submission IS NOT NULL AND note IS NOT NULL
            AND length(note) BETWEEN 1 AND 2000 AND (
                (kind = 'capture' AND before IS NULL AND after IS NULL) OR
                (kind = 'playback' AND before IS NOT NULL AND after IS NOT NULL
                 AND 0 <= before AND before <= after AND after <= 9007199254740991))))
);
