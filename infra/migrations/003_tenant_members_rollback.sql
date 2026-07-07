-- ROLLBACK: 003_tenant_members
DROP TRIGGER IF EXISTS trg_tenant_members_updated_at ON tenant_members;
DROP POLICY IF EXISTS tenant_members_isolation ON tenant_members;
DROP TABLE IF EXISTS tenant_members CASCADE;
