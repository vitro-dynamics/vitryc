-- Electric Postgres Sync publication (https://electric.ax/)
-- Never publish studio_private (tokens, principals, memberships).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'projection_reader') THEN
        CREATE ROLE projection_reader LOGIN REPLICATION;
    END IF;
END $$;

GRANT USAGE ON SCHEMA studio_sync, vitryc_sync TO projection_reader;
GRANT SELECT ON studio_sync.revisions TO projection_reader;
GRANT SELECT ON vitryc_sync.runs, vitryc_sync.spans TO projection_reader;

ALTER TABLE studio_sync.revisions REPLICA IDENTITY FULL;
ALTER TABLE vitryc_sync.runs REPLICA IDENTITY FULL;
ALTER TABLE vitryc_sync.spans REPLICA IDENTITY FULL;

DROP PUBLICATION IF EXISTS electric_publication_default;
CREATE PUBLICATION electric_publication_default FOR TABLE
    studio_sync.revisions,
    vitryc_sync.runs,
    vitryc_sync.spans;
