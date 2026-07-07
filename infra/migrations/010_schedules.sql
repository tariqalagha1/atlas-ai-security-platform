-- MIGRATION: 010_schedules
CREATE TABLE schedules (
    id                uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id         uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name              text NOT NULL,
    cron_expression   text NOT NULL,
    assessment_config jsonb NOT NULL DEFAULT '{}'::jsonb,
    target_ids        jsonb NOT NULL DEFAULT '[]'::jsonb,
    config            jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_active         boolean NOT NULL DEFAULT true,
    last_run_at       timestamptz,
    next_run_at       timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    deleted_at        timestamptz
);
CREATE INDEX idx_schedules_tenant ON schedules(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_schedules_active ON schedules(tenant_id, is_active) WHERE deleted_at IS NULL;

ALTER TABLE schedules ENABLE ROW LEVEL SECURITY;
CREATE POLICY schedules_isolation ON schedules
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE TRIGGER trg_schedules_updated_at
    BEFORE UPDATE ON schedules
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
