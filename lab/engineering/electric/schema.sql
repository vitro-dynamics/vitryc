-- Apply once, as a separate schema owner, to an empty disposable database.
-- Deliberately fail on existing objects. No logins, publications or slots created.
CREATE SCHEMA vitryc_private;
CREATE SCHEMA vitryc_sync;

CREATE TABLE vitryc_private.runtime_graph (
    project_id uuid NOT NULL,
    run_id text NOT NULL CHECK (length(run_id) BETWEEN 1 AND 128),
    stream_id uuid NOT NULL,
    -- history.validate allows 256 rows including the synthetic start row.
    version integer NOT NULL CHECK (version BETWEEN 1 AND 256),
    document text NOT NULL CHECK (octet_length(document) BETWEEN 1 AND 65536),
    PRIMARY KEY (project_id, run_id, version),
    UNIQUE (project_id, stream_id, version)
);

-- This is the only synchronization surface. Do not add the run name, pins or graph.
CREATE TABLE vitryc_sync.runtime_versions (
    project_id uuid NOT NULL,
    stream_id uuid NOT NULL,
    version integer NOT NULL,
    event_count integer NOT NULL CHECK (event_count BETWEEN 0 AND 255),
    PRIMARY KEY (project_id, stream_id, version),
    FOREIGN KEY (project_id, stream_id, version)
        REFERENCES vitryc_private.runtime_graph (project_id, stream_id, version)
);

CREATE FUNCTION vitryc_private.project_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    -- The graph includes a synthetic start row, not an observation.
    INSERT INTO vitryc_sync.runtime_versions (project_id, stream_id, version, event_count)
    VALUES (NEW.project_id, NEW.stream_id, NEW.version,
            json_array_length(NEW.document::json -> 'events') - 1);
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION vitryc_private.project_version() FROM PUBLIC;
CREATE TRIGGER project_version AFTER INSERT ON vitryc_private.runtime_graph
FOR EACH ROW EXECUTE FUNCTION vitryc_private.project_version();
