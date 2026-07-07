-- ROLLBACK: 011_webhooks
DROP TRIGGER IF EXISTS trg_webhooks_updated_at ON webhooks;
DROP POLICY IF EXISTS webhooks_isolation ON webhooks;
DROP TABLE IF EXISTS webhooks CASCADE;
