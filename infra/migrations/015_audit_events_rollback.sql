-- ROLLBACK: 015_audit_events
DROP POLICY IF EXISTS audit_events_isolation ON audit_events;
DROP TABLE IF EXISTS audit_events CASCADE;
