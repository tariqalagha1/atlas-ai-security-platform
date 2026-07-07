-- ROLLBACK: 010_schedules
DROP TRIGGER IF EXISTS trg_schedules_updated_at ON schedules;
DROP POLICY IF EXISTS schedules_isolation ON schedules;
DROP TABLE IF EXISTS schedules CASCADE;
