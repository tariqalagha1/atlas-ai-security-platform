-- =============================================================================
-- AISP Platform — Seed Data
-- Default admin organization, admin user, and RBAC roles
-- =============================================================================

-- =========================== DEFAULT TENANT ===========================
-- Admin organization (the platform's own tenant)
INSERT INTO tenants (id, name, slug, display_name, config, tier, is_active, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000001',
    'AISP Admin',
    'aisp-admin',
    'AISP Platform Administration',
    '{
        "max_users": 1000,
        "features": ["*"],
        "branding": {"primary_color": "#1a365d", "logo_url": null},
        "limits": {"assessments_per_month": 100000, "targets": 50000, "api_keys": 100},
        "sso_config": null
    }'::jsonb,
    'enterprise',
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- Default demo tenant for new users
INSERT INTO tenants (id, name, slug, display_name, config, tier, is_active, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000002',
    'Demo Organization',
    'demo',
    'Demo Organization',
    '{
        "max_users": 10,
        "features": ["assessments", "findings", "schedules", "webhooks", "notifications"],
        "branding": {"primary_color": "#3182ce"},
        "limits": {"assessments_per_month": 50, "targets": 20, "api_keys": 5},
        "sso_config": null
    }'::jsonb,
    'free',
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- =========================== ADMIN USERS ===========================
-- Superadmin (bcrypt hash of 'admin123!' — CHANGE IN PRODUCTION)
INSERT INTO users (id, email, password_hash, display_name, config, role, is_active, email_verified, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000010',
    'admin@aisp.local',
    '$2b$12$LJ3m4ys3GZkWxHgFhDPOueq1qCnvx.5qBfLYQxV9JxGq4CFJkXKDe',
    'Platform Admin',
    '{
        "mfa_enabled": false,
        "mfa_type": null,
        "timezone": "UTC",
        "locale": "en-US",
        "preferences": {"theme": "dark", "notifications": true}
    }'::jsonb,
    'superadmin',
    true,
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- Default demo admin
INSERT INTO users (id, email, password_hash, display_name, config, role, is_active, email_verified, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000011',
    'demo@aisp.local',
    '$2b$12$LJ3m4ys3GZkWxHgFhDPOueq1qCnvx.5qBfLYQxV9JxGq4CFJkXKDe',
    'Demo Admin',
    '{
        "mfa_enabled": false,
        "timezone": "America/New_York",
        "locale": "en-US",
        "preferences": {"theme": "system", "notifications": true}
    }'::jsonb,
    'admin',
    true,
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- Demo analyst user
INSERT INTO users (id, email, password_hash, display_name, config, role, is_active, email_verified, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000012',
    'analyst@aisp.local',
    '$2b$12$LJ3m4ys3GZkWxHgFhDPOueq1qCnvx.5qBfLYQxV9JxGq4CFJkXKDe',
    'Demo Analyst',
    '{
        "mfa_enabled": false,
        "timezone": "America/Chicago",
        "locale": "en-US",
        "preferences": {"theme": "light", "notifications": true}
    }'::jsonb,
    'analyst',
    true,
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- Demo viewer user
INSERT INTO users (id, email, password_hash, display_name, config, role, is_active, email_verified, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000013',
    'viewer@aisp.local',
    '$2b$12$LJ3m4ys3GZkWxHgFhDPOueq1qCnvx.5qBfLYQxV9JxGq4CFJkXKDe',
    'Demo Viewer',
    '{
        "mfa_enabled": false,
        "timezone": "America/Denver",
        "locale": "en-US",
        "preferences": {"theme": "system", "notifications": false}
    }'::jsonb,
    'viewer',
    true,
    true,
    now(),
    now()
) ON CONFLICT (id) DO NOTHING;

-- =========================== TENANT MEMBERSHIPS ===========================
-- Superadmin in admin tenant
INSERT INTO tenant_members (id, tenant_id, user_id, role, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000100',
    '00000000-0000-4000-a000-000000000001',
    '00000000-0000-4000-a000-000000000010',
    'owner',
    '{"permissions": ["*"]}'::jsonb,
    now(),
    now()
) ON CONFLICT (tenant_id, user_id) DO NOTHING;

-- Demo admin in demo tenant
INSERT INTO tenant_members (id, tenant_id, user_id, role, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000101',
    '00000000-0000-4000-a000-000000000002',
    '00000000-0000-4000-a000-000000000011',
    'owner',
    '{"permissions": ["manage_users", "manage_targets", "manage_assessments", "manage_schedules", "manage_webhooks", "view_all"]}'::jsonb,
    now(),
    now()
) ON CONFLICT (tenant_id, user_id) DO NOTHING;

-- Demo analyst in demo tenant
INSERT INTO tenant_members (id, tenant_id, user_id, role, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000102',
    '00000000-0000-4000-a000-000000000002',
    '00000000-0000-4000-a000-000000000012',
    'member',
    '{"permissions": ["view_targets", "manage_assessments", "manage_findings", "view_all"]}'::jsonb,
    now(),
    now()
) ON CONFLICT (tenant_id, user_id) DO NOTHING;

-- Demo viewer in demo tenant
INSERT INTO tenant_members (id, tenant_id, user_id, role, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000103',
    '00000000-0000-4000-a000-000000000002',
    '00000000-0000-4000-a000-000000000013',
    'viewer',
    '{"permissions": ["view_targets", "view_assessments", "view_findings"]}'::jsonb,
    now(),
    now()
) ON CONFLICT (tenant_id, user_id) DO NOTHING;

-- =========================== SAMPLE TARGETS (Demo Tenant) ===========================
INSERT INTO targets (id, tenant_id, name, type, identifier, config, tags, is_active, created_at, updated_at)
VALUES
(
    '00000000-0000-4000-a000-000000000200',
    '00000000-0000-4000-a000-000000000002',
    'Demo Web Server',
    'host',
    '192.168.1.100',
    '{"scan_options": {"ports": "1-1000", "intensity": "normal"}}'::jsonb,
    '["production", "web"]'::jsonb,
    true,
    now(),
    now()
),
(
    '00000000-0000-4000-a000-000000000201',
    '00000000-0000-4000-a000-000000000002',
    'Demo API Gateway',
    'api_endpoint',
    'https://api.demo.local',
    '{"scan_options": {"method": "GET,POST", "auth_header": "Bearer {{api_key}}"}}'::jsonb,
    '["production", "api"]'::jsonb,
    true,
    now(),
    now()
),
(
    '00000000-0000-4000-a000-000000000202',
    '00000000-0000-4000-a000-000000000002',
    'Demo Repository',
    'repository',
    'https://github.com/demo/example-repo',
    '{"scan_options": {"branch": "main", "depth": 50}}'::jsonb,
    '["development", "source"]'::jsonb,
    true,
    now(),
    now()
);

-- =========================== SAMPLE SCHEDULE (Demo Tenant) ===========================
INSERT INTO schedules (id, tenant_id, name, cron_expression, assessment_config, target_ids, config, is_active, next_run_at, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000300',
    '00000000-0000-4000-a000-000000000002',
    'Weekly Vulnerability Scan',
    '0 2 * * SUN',
    '{
        "type": "vulnerability",
        "scanner": "default",
        "profiles": ["basic", "owasp-top-10"],
        "rulesets": ["cve-critical", "cve-high"]
    }'::jsonb,
    '["00000000-0000-4000-a000-000000000200", "00000000-0000-4000-a000-000000000201"]'::jsonb,
    '{"retry_on_failure": true, "max_retries": 2, "timeout_minutes": 120}'::jsonb,
    true,
    now() + INTERVAL '6 days',
    now(),
    now()
);

-- =========================== SAMPLE WEBHOOK (Demo Tenant) ===========================
INSERT INTO webhooks (id, tenant_id, name, url, events, headers, config, is_active, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000400',
    '00000000-0000-4000-a000-000000000002',
    'Slack Notifications',
    'https://hooks.slack.com/services/{{slack_webhook_path}}',
    '["assessment.completed", "finding.critical", "finding.resolved"]'::jsonb,
    '{"Content-Type": "application/json"}'::jsonb,
    '{"retry_config": {"max_attempts": 3, "backoff": "exponential"}, "timeout_ms": 5000, "verify_ssl": true}'::jsonb,
    true,
    now(),
    now()
);

-- =========================== DEFAULT NOTIFICATION PREFERENCES ===========================
-- Enable email notifications for critical findings (demo admin)
INSERT INTO notification_preferences (id, user_id, channel, event_type, is_enabled, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000500',
    '00000000-0000-4000-a000-000000000011',
    'email',
    'finding.critical',
    true,
    '{"email_address": "demo@aisp.local"}'::jsonb,
    now(),
    now()
) ON CONFLICT (user_id, channel, event_type) DO NOTHING;

-- Enable in-app for all assessment events (demo admin)
INSERT INTO notification_preferences (id, user_id, channel, event_type, is_enabled, config, created_at, updated_at)
VALUES (
    '00000000-0000-4000-a000-000000000501',
    '00000000-0000-4000-a000-000000000011',
    'in_app',
    'assessment.*',
    true,
    '{}'::jsonb,
    now(),
    now()
) ON CONFLICT (user_id, channel, event_type) DO NOTHING;

-- =========================== RBAC ROLE REFERENCE (Seeded as YAML/JSON docs) ===========================
-- These are documented inline for reference; actual enforcement is via tenant_members.role + permissions JSONB
--
-- superadmin: Platform-wide, all tenants, all resources, all actions
-- owner:       Full control over a single tenant (create/read/update/delete all resources, manage members)
-- admin:       Manage resources within tenant (cannot delete tenant or transfer ownership)
-- member:      CRUD on assessments, findings, targets; read-only on config/schedules
-- analyst:     Read + create findings; read assessments/targets
-- viewer:      Read-only access to all resources within tenant
-- user:        Self-profile management only
