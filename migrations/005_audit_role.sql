-- Least-privilege append-only role for mcp_audit_log (production hardening).
-- Idempotent and safe to run during database initialization or admin setup.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'payboundary_audit_writer') THEN
        CREATE ROLE payboundary_audit_writer NOLOGIN;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO payboundary_audit_writer;
GRANT SELECT, INSERT ON TABLE mcp_audit_log TO payboundary_audit_writer;
GRANT USAGE, SELECT ON SEQUENCE mcp_audit_log_audit_id_seq TO payboundary_audit_writer;
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE mcp_audit_log FROM payboundary_audit_writer;
