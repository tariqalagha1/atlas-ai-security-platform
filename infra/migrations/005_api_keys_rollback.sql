-- ROLLBACK: 005_api_keys
DROP TRIGGER IF EXISTS trg_api_keys_updated_at ON api_keys;
DROP POLICY IF EXISTS api_keys_isolation ON api_keys;
DROP TABLE IF EXISTS api_keys CASCADE;
