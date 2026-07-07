-- MIGRATION: 007_assessments
CREATE TABLE assessments (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    target_id       uuid REFERENCES targets(id) ON DELETE SET NULL,
    name            text NOT NULL,
    type            text NOT NULL CHECK (type IN ('vulnerability','compliance','penetration','security_review','custom')),
    status          text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','running','completed','failed','cancelled')),
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    results         jsonb NOT NULL DEFAULT '{}'::jsonb,
    score           numeric(5,2),
    started_at      timestamptz,
    completed_at    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_assessments_tenant ON assessments(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_assessments_target ON assessments(target_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_assessments_status ON assessments(tenant_id, status) WHERE deleted_at IS NULL;

ALTER TABLE assessments ENABLE ROW LEVEL SECURITY;
CREATE POLICY assessments_isolation ON assessments
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE TRIGGER trg_assessments_updated_at
    BEFORE UPDATE ON assessments
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
