-- ROLLBACK: 004_sessions
DROP POLICY IF EXISTS sessions_isolation ON sessions;
DROP TABLE IF EXISTS sessions CASCADE;
