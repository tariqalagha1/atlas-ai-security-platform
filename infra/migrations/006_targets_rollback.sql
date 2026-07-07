-- ROLLBACK: 006_targets
DROP TRIGGER IF EXISTS trg_targets_updated_at ON targets;
DROP POLICY IF EXISTS targets_isolation ON targets;
DROP TABLE IF EXISTS targets CASCADE;
