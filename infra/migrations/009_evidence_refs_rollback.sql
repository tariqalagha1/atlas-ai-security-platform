-- ROLLBACK: 009_evidence_refs
DROP POLICY IF EXISTS evidence_refs_isolation ON evidence_refs;
DROP TABLE IF EXISTS evidence_refs CASCADE;
