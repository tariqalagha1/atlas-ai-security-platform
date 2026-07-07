-- ROLLBACK: 007_assessments
DROP TRIGGER IF EXISTS trg_assessments_updated_at ON assessments;
DROP POLICY IF EXISTS assessments_isolation ON assessments;
DROP TABLE IF EXISTS assessments CASCADE;
