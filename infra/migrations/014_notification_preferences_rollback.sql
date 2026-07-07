-- ROLLBACK: 014_notification_preferences
DROP TRIGGER IF EXISTS trg_notification_preferences_updated_at ON notification_preferences;
DROP POLICY IF EXISTS notification_preferences_isolation ON notification_preferences;
DROP TABLE IF EXISTS notification_preferences CASCADE;
