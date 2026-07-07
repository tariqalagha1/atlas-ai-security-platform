-- MIGRATION: 015_audit_events
CREATE TABLE audit_events (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid REFERENCES tenants(id) ON DELETE SET NULL,
    user_id         uuid REFERENCES users(id) ON DELETE SET NULL,
    action          text NOT NULL,
    resource_type   text,
    resource_id     uuid,
    details         jsonb NOT NULL DEFAULT '{}'::jsonb,
    ip_address      inet,
    user_agent      text,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_events_tenant   ON audit_events(tenant_id, created_at DESC);
CREATE INDEX idx_audit_events_user     ON audit_events(user_id, created_at DESC);
CREATE INDEX idx_audit_events_action   ON audit_events(action, created_at DESC);
CREATE INDEX idx_audit_events_resource ON audit_events(resource_type, resource_id) WHERE resource_id IS NOT NULL;

ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_events_isolation ON audit_events
    FOR SELECT USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid OR
                      current_setting('app.current_user_role', true) = 'superadmin');
