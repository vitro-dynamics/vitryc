-- Disposable demo only, installed before the first review. The host maps a
-- bearer credential to a fixed login; clients never choose a database role.
CREATE ROLE studio_member NOLOGIN;
CREATE ROLE alice LOGIN IN ROLE studio_member;
CREATE ROLE ben LOGIN IN ROLE studio_member;
CREATE ROLE cleo LOGIN IN ROLE studio_member;
CREATE TABLE vitryc_private.members (
    project_id uuid NOT NULL,
    reviewer name NOT NULL,
    PRIMARY KEY (project_id, reviewer)
);
ALTER TABLE vitryc_private.reviews ADD COLUMN reviewer name NOT NULL DEFAULT current_user;
GRANT USAGE ON SCHEMA vitryc_private TO studio_member;
GRANT SELECT ON vitryc_private.members, vitryc_private.reviews TO studio_member;
GRANT INSERT (project_id, stream_id, version, submission_id, packet_pin, receipt)
    ON vitryc_private.reviews TO studio_member;
ALTER TABLE vitryc_private.members ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_membership ON vitryc_private.members FOR SELECT TO studio_member
    USING (reviewer = current_user);
ALTER TABLE vitryc_private.reviews ENABLE ROW LEVEL SECURITY;
CREATE POLICY project_history ON vitryc_private.reviews FOR SELECT TO studio_member
    USING (project_id IN (SELECT project_id FROM vitryc_private.members));
CREATE POLICY project_append ON vitryc_private.reviews FOR INSERT TO studio_member
    WITH CHECK (reviewer = current_user AND
        project_id IN (SELECT project_id FROM vitryc_private.members));
-- Keep the original private adapter available to the trusted host, not to reviewers.
CREATE POLICY host_access ON vitryc_private.reviews TO app_writer USING (true);
