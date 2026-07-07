-- MIGRATION: 013_notifications
CREATE TABLE notifications (
    id              uuid PRIMARY KEY DEFAULT uuid_v7(),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         uuid REFERENCES users(id) ON DELETE CASCADE,
    type            text NOT NULL CHECK (type IN ('info','warning','alert','action_required','system')),
    title           text NOT NULL,
    body            text,
    source          text,
    source_id       uuid,
    is_read         boolean NOT NULL DEFAULT false,
    read_at         timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_notifications_user   ON notifications(user_id, created_at DESC);
CREATE INDEX idx_notifications_tenant ON notifications(tenant_id, created_at DESC);
CREATE INDEX idx_notifications_unread ON notifications(user_id) WHERE NOT is_read;

ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
CREATE POLICY notifications_isolation ON notifications
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);
