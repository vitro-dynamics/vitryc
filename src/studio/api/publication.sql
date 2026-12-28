-- Optional: run once as the operator on a fresh, isolated logical-replication cluster.
-- Supply login credentials to the Electric process separately. Never publish studio_private.
CREATE ROLE projection_reader LOGIN REPLICATION;
GRANT USAGE ON SCHEMA studio_sync TO projection_reader;
GRANT SELECT ON studio_sync.revisions TO projection_reader;
ALTER TABLE studio_sync.revisions REPLICA IDENTITY FULL;
CREATE PUBLICATION electric_publication_default FOR TABLE studio_sync.revisions;
