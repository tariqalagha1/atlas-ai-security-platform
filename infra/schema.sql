-- ============================================================================
-- AISP Platform — Core Database Schema
-- All 15 tables with UUID v7 PKs, JSONB config, RLS, indexes, foreign keys
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- UUID v7 generator function
CREATE OR REPLACE FUNCTION uuid_v7() RETURNS uuid AS $$
DECLARE
  ts_ms bigint := (extract(epoch FROM clock_timestamp()) * 1000)::bigint;
  ts_hex text := lpad(to_hex(ts_ms), 12, '0');
  rand_hex text := substring(encode(gen_random_bytes(10), 'hex') FROM 1 FOR 20);
BEGIN
  RETURN (ts_hex || rand_hex)::uuid;
END;
$$ LANGUAGE plpgsql VOLATILE;

-- ===================== 01_tenants =====================
CREATE TABLE tenants (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    name            text NOT NULL,
    slug            text NOT NULL UNIQUE,
    display_name    text,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    tier            text NOT NULL DEFAULT 'free' CHECK (tier IN ('free','pro','enterprise')),
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_tenants_slug ON tenants(slug) WHERE deleted_at IS NULL;
COMMENT ON COLUMN tenants.config IS 'JSONB: {max_users, features, branding, limits, sso_config}';

-- ===================== 02_users =====================
CREATE TABLE users (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    email           text NOT NULL UNIQUE,
    password_hash   text,
    display_name    text,
    avatar_url      text,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    role            text NOT NULL DEFAULT 'user' CHECK (role IN ('superadmin','admin','analyst','viewer','user')),
    is_active       boolean NOT NULL DEFAULT true,
    email_verified  boolean NOT NULL DEFAULT false,
    last_login_at   timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_users_email ON users(email) WHERE deleted_at IS NULL;
COMMENT ON COLUMN users.config IS 'JSONB: {mfa_enabled, mfa_type, timezone, locale, preferences}';

-- ===================== 03_tenant_members =====================
CREATE TABLE tenant_members (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            text NOT NULL DEFAULT 'member' CHECK (role IN ('owner','admin','member','viewer')),
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    joined_at       timestamptz NOT NULL DEFAULT now(),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE(tenant_id, user_id)
);
CREATE INDEX idx_tenant_members_tenant ON tenant_members(tenant_id);
CREATE INDEX idx_tenant_members_user   ON tenant_members(user_id);
COMMENT ON COLUMN tenant_members.config IS 'JSONB: {permissions: [...], invite_token, invited_by}';

-- ===================== 04_sessions =====================
CREATE TABLE sessions (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      text NOT NULL UNIQUE,
    ip_address      inet,
    user_agent      text,
    expires_at      timestamptz NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    revoked_at      timestamptz
);
CREATE INDEX idx_sessions_user    ON sessions(user_id);
CREATE INDEX idx_sessions_expires ON sessions(expires_at) WHERE revoked_at IS NULL;

-- ===================== 05_api_keys =====================
CREATE TABLE api_keys (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id) ON DELETE SET NULL,
    name            text NOT NULL,
    key_hash        text NOT NULL UNIQUE,
    prefix          text NOT NULL,          -- first 8 chars for identification
    scopes          jsonb NOT NULL DEFAULT '[]'::jsonb,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    last_used_at    timestamptz,
    expires_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    revoked_at      timestamptz
);
CREATE INDEX idx_api_keys_tenant ON api_keys(tenant_id) WHERE revoked_at IS NULL;
CREATE INDEX idx_api_keys_prefix ON api_keys(prefix) WHERE revoked_at IS NULL;
COMMENT ON COLUMN api_keys.scopes IS 'JSONB: ["read:assessments","write:findings",...]';

-- ===================== 06_targets =====================
CREATE TABLE targets (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name            text NOT NULL,
    type            text NOT NULL CHECK (type IN ('host','ip_range','domain','cloud_account','kubernetes_cluster','api_endpoint','repository','custom')),
    identifier      text NOT NULL,          -- IP, hostname, URI, account ID, etc.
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
COMMENT ON COLUMN targets.config  IS 'JSONB: {credentials_ref, proxy, scan_options, exclusions}';

-- ===================== 07_assessments =====================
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
COMMENT ON COLUMN assessments.config  IS 'JSONB: {scanner, profiles, rulesets, schedule_id}';
COMMENT ON COLUMN assessments.results IS 'JSONB: {summary, statistics, raw_path}';

-- ===================== 08_findings =====================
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
CREATE INDEX idx_findings_assessment   ON findings(assessment_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_tenant       ON findings(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_severity     ON findings(tenant_id, severity) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_status       ON findings(tenant_id, status) WHERE deleted_at IS NULL;
CREATE INDEX idx_findings_cve          ON findings(cve_id) WHERE cve_id IS NOT NULL AND deleted_at IS NULL;
COMMENT ON COLUMN findings.config IS 'JSONB: {source_tool, raw_finding_path, affected_assets: [...], references: [...]}';

-- ===================== 09_evidence_refs =====================
CREATE TABLE evidence_refs (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    finding_id      uuid NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    type            text NOT NULL CHECK (type IN ('screenshot','log','packet_capture','code_snippet','file','url','note','raw_output')),
    storage_path    text NOT NULL,          -- S3/object-store path
    mime_type       text,
    size_bytes      bigint,
    hash_sha256     text,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_evidence_refs_finding ON evidence_refs(finding_id);
COMMENT ON COLUMN evidence_refs.config IS 'JSONB: {source_tool, collection_method, encrypted, retention_days}';

-- ===================== 10_schedules =====================
CREATE TABLE schedules (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name            text NOT NULL,
    cron_expression text NOT NULL,
    assessment_config jsonb NOT NULL DEFAULT '{}'::jsonb,
    target_ids      jsonb NOT NULL DEFAULT '[]'::jsonb,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_active       boolean NOT NULL DEFAULT true,
    last_run_at     timestamptz,
    next_run_at     timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_schedules_tenant ON schedules(tenant_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_schedules_active ON schedules(tenant_id, is_active) WHERE deleted_at IS NULL;
COMMENT ON COLUMN schedules.config IS 'JSONB: {retry_on_failure, max_retries, timeout_minutes, notifications}';

-- ===================== 11_webhooks =====================
CREATE TABLE webhooks (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name            text NOT NULL,
    url             text NOT NULL,
    secret_hash     text,
    events          jsonb NOT NULL DEFAULT '[]'::jsonb,
    headers         jsonb NOT NULL DEFAULT '{}'::jsonb,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_active       boolean NOT NULL DEFAULT true,
    last_triggered_at timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_webhooks_tenant ON webhooks(tenant_id) WHERE deleted_at IS NULL;
COMMENT ON COLUMN webhooks.events IS 'JSONB: ["assessment.completed","finding.created","finding.resolved",...]';
COMMENT ON COLUMN webhooks.config IS 'JSONB: {retry_config, timeout_ms, verify_ssl, max_consecutive_failures}';

-- ===================== 12_webhook_deliveries =====================
CREATE TABLE webhook_deliveries (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    webhook_id      uuid NOT NULL REFERENCES webhooks(id) ON DELETE CASCADE,
    event           text NOT NULL,
    payload         jsonb NOT NULL DEFAULT '{}'::jsonb,
    request_headers jsonb NOT NULL DEFAULT '{}'::jsonb,
    response_status smallint,
    response_body   text,
    response_time_ms integer,
    status          text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','success','failed','retrying','exhausted')),
    attempt_count   smallint NOT NULL DEFAULT 1,
    error_message   text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    completed_at    timestamptz
);
CREATE INDEX idx_webhook_deliveries_webhook ON webhook_deliveries(webhook_id, created_at DESC);
CREATE INDEX idx_webhook_deliveries_status  ON webhook_deliveries(status) WHERE status IN ('pending','retrying');

-- ===================== 13_notifications =====================
CREATE TABLE notifications (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id) ON DELETE CASCADE,
    type            text NOT NULL CHECK (type IN ('info','warning','alert','action_required','system')),
    title           text NOT NULL,
    body            text,
    source          text,                   -- e.g. 'finding.created', 'assessment.completed'
    source_id       uuid,                   -- FK reference (polymorphic)
    is_read         boolean NOT NULL DEFAULT false,
    read_at         timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_notifications_user   ON notifications(user_id, created_at DESC);
CREATE INDEX idx_notifications_tenant ON notifications(tenant_id, created_at DESC);
CREATE INDEX idx_notifications_unread ON notifications(user_id) WHERE NOT is_read;

-- ===================== 14_notification_preferences =====================
CREATE TABLE notification_preferences (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel         text NOT NULL CHECK (channel IN ('email','in_app','webhook','slack','teams','sms')),
    event_type      text NOT NULL,          -- e.g. 'finding.critical', 'assessment.completed'
    is_enabled      boolean NOT NULL DEFAULT true,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE(user_id, channel, event_type)
);
CREATE INDEX idx_notif_prefs_user ON notification_preferences(user_id);
COMMENT ON COLUMN notification_preferences.config IS 'JSONB: {email_address, slack_webhook_url, quiet_hours: {start, end}}';

-- ===================== 15_audit_events =====================
CREATE TABLE audit_events (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid REFERENCES tenants(id) ON DELETE SET NULL,
    user_id         uuid REFERENCES users(id) ON DELETE SET NULL,
    action          text NOT NULL,           -- e.g. 'user.login', 'assessment.delete', 'api_key.create'
    resource_type   text,                    -- e.g. 'assessment', 'finding', 'user'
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
COMMENT ON COLUMN audit_events.details IS 'JSONB: {previous_state, new_state, changes, metadata, request_id}';

-- ===================== RLS Policies =====================
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE targets ENABLE ROW LEVEL SECURITY;
ALTER TABLE assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_refs ENABLE ROW LEVEL SECURITY;
ALTER TABLE schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE webhooks ENABLE ROW LEVEL SECURITY;
ALTER TABLE webhook_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

-- Tenant isolation: users see data belonging to their tenant(s)
-- Note: In production, use a runtime parameter set at connection time
CREATE POLICY tenant_isolation ON tenants
    FOR ALL USING (id = current_setting('app.current_tenant_id', true)::uuid OR
                   current_setting('app.current_user_role', true) = 'superadmin');

CREATE POLICY users_self ON users
    FOR SELECT USING (id = current_setting('app.current_user_id', true)::uuid OR
                      current_setting('app.current_user_role', true) = 'superadmin');

CREATE POLICY tenant_members_isolation ON tenant_members
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY api_keys_isolation ON api_keys
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY targets_isolation ON targets
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY assessments_isolation ON assessments
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY findings_isolation ON findings
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY evidence_refs_isolation ON evidence_refs
    FOR ALL USING (finding_id IN (
        SELECT id FROM findings
        WHERE tenant_id = current_setting('app.current_tenant_id', true)::uuid
    ));

CREATE POLICY schedules_isolation ON schedules
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY webhooks_isolation ON webhooks
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY webhook_deliveries_isolation ON webhook_deliveries
    FOR ALL USING (webhook_id IN (
        SELECT id FROM webhooks
        WHERE tenant_id = current_setting('app.current_tenant_id', true)::uuid
    ));

CREATE POLICY notifications_isolation ON notifications
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY notification_preferences_isolation ON notification_preferences
    FOR ALL USING (user_id = current_setting('app.current_user_id', true)::uuid OR
                   current_setting('app.current_user_role', true) = 'superadmin');

CREATE POLICY audit_events_isolation ON audit_events
    FOR SELECT USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid OR
                      current_setting('app.current_user_role', true) = 'superadmin');

-- Trigger: auto-update updated_at
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_tenants_updated_at                BEFORE UPDATE ON tenants                FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_users_updated_at                  BEFORE UPDATE ON users                  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_tenant_members_updated_at         BEFORE UPDATE ON tenant_members         FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_api_keys_updated_at               BEFORE UPDATE ON api_keys               FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_targets_updated_at                BEFORE UPDATE ON targets                FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_assessments_updated_at            BEFORE UPDATE ON assessments            FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_findings_updated_at               BEFORE UPDATE ON findings               FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_schedules_updated_at              BEFORE UPDATE ON schedules              FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_webhooks_updated_at               BEFORE UPDATE ON webhooks               FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_notification_preferences_updated_at BEFORE UPDATE ON notification_preferences FOR EACH ROW EXECUTE FUNCTION update_updated_at();
