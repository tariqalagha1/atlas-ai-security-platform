-- MIGRATION: 011_webhooks
CREATE TABLE webhooks (
    id                uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id         uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name              text NOT NULL,
    url               text NOT NULL,
    secret_hash       text,
    events            jsonb NOT NULL DEFAULT '[]'::jsonb,
    headers           jsonb NOT NULL DEFAULT '{}'::jsonb,
    config            jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_active         boolean NOT NULL DEFAULT true,
    last_triggered_at timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    deleted_at        timestamptz
);
CREATE INDEX idx_webhooks_tenant ON webhooks(tenant_id) WHERE deleted_at IS NULL;
COMMENT ON COLUMN webhooks.events IS 'JSONB: ["assessment.completed","finding.created",...]';

ALTER TABLE webhooks ENABLE ROW LEVEL SECURITY;
CREATE POLICY webhooks_isolation ON webhooks
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE TRIGGER trg_webhooks_updated_at
    BEFORE UPDATE ON webhooks
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
