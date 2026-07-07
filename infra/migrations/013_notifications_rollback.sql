-- ROLLBACK: 013_notifications
DROP POLICY IF EXISTS notifications_isolation ON notifications;
DROP TABLE IF EXISTS notifications CASCADE;
