-- MIGRATION: 012_webhook_deliveries
CREATE TABLE webhook_deliveries (
    id                uuid PRIMARY KEY DEFAULT uuid_v7(),
    webhook_id        uuid NOT NULL REFERENCES webhooks(id) ON DELETE CASCADE,
    event             text NOT NULL,
    payload           jsonb NOT NULL DEFAULT '{}'::jsonb,
    request_headers   jsonb NOT NULL DEFAULT '{}'::jsonb,
    response_status   smallint,
    response_body     text,
    response_time_ms  integer,
    status            text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','success','failed','retrying','exhausted')),
    attempt_count     smallint NOT NULL DEFAULT 1,
    error_message     text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    completed_at      timestamptz
);
CREATE INDEX idx_webhook_deliveries_webhook ON webhook_deliveries(webhook_id, created_at DESC);
CREATE INDEX idx_webhook_deliveries_status  ON webhook_deliveries(status) WHERE status IN ('pending','retrying');

ALTER TABLE webhook_deliveries ENABLE ROW LEVEL SECURITY;
CREATE POLICY webhook_deliveries_isolation ON webhook_deliveries
    FOR ALL USING (webhook_id IN (
        SELECT id FROM webhooks
        WHERE tenant_id = current_setting('app.current_tenant_id', true)::uuid
    ));
