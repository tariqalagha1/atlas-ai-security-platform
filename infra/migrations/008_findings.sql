-- MIGRATION: 008_findings
CREATE TABLE findings (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    assessment_id   uuid NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title           text NOT NULL,
    description     text,
    severity        text NOT NULL DEFAULT 'info' CHECK (severity IN ('critical','high','medium','low','info')),
    status          text NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','resolved','false_positive','wont_fix','accepted_risk')),
    cve_id          text,
    cvss_score      numeric(3,1),
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    remediation     text,
    discovered_at   timestamptz NOT NULL DEFAULT now(),
    resolved_at     timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_findings_assessment ON findings(assessment_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_tenant     ON findings(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_severity   ON findings(tenant_id, severity) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_status     ON findings(tenant_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_cve        ON findings(cve_id) WHERE cve_id IS NOT NULL AND deleted_at IS NULL;

ALTER TABLE findings ENABLE ROW LEVEL SECURITY;
CREATE POLICY findings_isolation ON findings
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE TRIGGER trg_findings_updated_at
    BEFORE UPDATE ON findings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
