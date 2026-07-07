-- MIGRATION: 006_targets
CREATE TABLE targets (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name            text NOT NULL,
    type            text NOT NULL CHECK (type IN ('host','ip_range','domain','cloud_account','kubernetes_cluster','api_endpoint','repository','custom')),
    identifier      text NOT NULL,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    tags            jsonb NOT NULL DEFAULT '[]'::jsonb,
    is_active       boolean NOT NULL DEFAULT true,
    last_scanned_at timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_targets_tenant ON targets(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_targets_type   ON targets(tenant_id, type) WHERE deleted_at IS NULL;

ALTER TABLE targets ENABLE ROW LEVEL SECURITY;
CREATE POLICY targets_isolation ON targets
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE TRIGGER trg_targets_updated_at
    BEFORE UPDATE ON targets
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
