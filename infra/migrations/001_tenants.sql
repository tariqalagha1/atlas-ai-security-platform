-- MIGRATION: 001_tenants
-- Creates the tenants table with UUID v7 PK, JSONB config, and RLS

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

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenants
    FOR ALL USING (id = current_setting('app.current_tenant_id', true)::uuid OR
                   current_setting('app.current_user_role', true) = 'superadmin');

CREATE TRIGGER trg_tenants_updated_at
    BEFORE UPDATE ON tenants
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
