-- ROLLBACK: 012_webhook_deliveries
DROP POLICY IF EXISTS webhook_deliveries_isolation ON webhook_deliveries;
DROP TABLE IF EXISTS webhook_deliveries CASCADE;
