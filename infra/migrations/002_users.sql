-- MIGRATION: 002_users
-- Creates the users table with UUID v7 PK, JSONB config, and RLS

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

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
CREATE POLICY users_self ON users
    FOR SELECT USING (id = current_setting('app.current_user_id', true)::uuid OR
                      current_setting('app.current_user_role', true) = 'superadmin');

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
