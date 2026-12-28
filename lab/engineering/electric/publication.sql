-- Optional manual-mode Electric setup after schema.sql, in a fresh lab DB only.
-- Use the default stream ID. Never include vitryc_private in this publication.
ALTER TABLE vitryc_sync.runtime_versions REPLICA IDENTITY FULL;
ALTER TABLE vitryc_sync.review_versions REPLICA IDENTITY FULL;
CREATE PUBLICATION electric_publication_default FOR TABLE vitryc_sync.runtime_versions, vitryc_sync.review_versions;
