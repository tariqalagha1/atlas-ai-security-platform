-- ROLLBACK: 001_tenants
DROP TRIGGER IF EXISTS trg_tenants_updated_at ON tenants;
DROP POLICY IF EXISTS tenant_isolation ON tenants;
DROP TABLE IF EXISTS tenants CASCADE;
