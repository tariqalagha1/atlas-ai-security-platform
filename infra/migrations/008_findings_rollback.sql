-- ROLLBACK: 008_findings
DROP TRIGGER IF EXISTS trg_findings_updated_at ON findings;
DROP POLICY IF EXISTS findings_isolation ON findings;
DROP TABLE IF EXISTS findings CASCADE;
