-- MIGRATION: 014_notification_preferences
CREATE TABLE notification_preferences (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel         text NOT NULL CHECK (channel IN ('email','in_app','webhook','slack','teams','sms')),
    event_type      text NOT NULL,
    is_enabled      boolean NOT NULL DEFAULT true,
    config          jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE(user_id, channel, event_type)
);
CREATE INDEX idx_notif_prefs_user ON notification_preferences(user_id);

ALTER TABLE notification_preferences ENABLE ROW LEVEL SECURITY;
CREATE POLICY notification_preferences_isolation ON notification_preferences
    FOR ALL USING (user_id = current_setting('app.current_user_id', true)::uuid OR
                   current_setting('app.current_user_role', true) = 'superadmin');

CREATE TRIGGER trg_notification_preferences_updated_at
    BEFORE UPDATE ON notification_preferences
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
