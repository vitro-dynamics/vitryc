-- Separate from both the runtime trace and its findings. The trusted host owns
-- (project, stream, packet) associations and supplies explicit submission IDs.
CREATE TABLE vitryc_private.reviews (
    project_id uuid NOT NULL,
    stream_id uuid NOT NULL,
    version integer NOT NULL CHECK (version BETWEEN 1 AND 255),
    submission_id uuid NOT NULL,
    packet_pin text NOT NULL CHECK (packet_pin ~ '^[0-9a-f]{64}$'),
    receipt bytea NOT NULL CHECK (octet_length(receipt) BETWEEN 1 AND 32768),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (project_id, stream_id, version),
    UNIQUE (project_id, stream_id, submission_id)
);

-- Number of reviews only. No notes, pins, disposition, reviewer, action or policy details.
CREATE TABLE vitryc_sync.review_versions (
    project_id uuid NOT NULL,
    stream_id uuid NOT NULL,
    version integer NOT NULL,
    event_count integer NOT NULL CHECK (event_count = version),
    PRIMARY KEY (project_id, stream_id, version),
    FOREIGN KEY (project_id, stream_id, version)
        REFERENCES vitryc_private.reviews (project_id, stream_id, version)
);

CREATE FUNCTION vitryc_private.project_review() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    INSERT INTO vitryc_sync.review_versions (project_id, stream_id, version, event_count)
    VALUES (NEW.project_id, NEW.stream_id, NEW.version, NEW.version);
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION vitryc_private.project_review() FROM PUBLIC;
CREATE TRIGGER insert_review AFTER INSERT ON vitryc_private.reviews
FOR EACH ROW EXECUTE FUNCTION vitryc_private.project_review();
