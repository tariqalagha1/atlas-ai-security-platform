-- ROLLBACK: 002_users
DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
DROP POLICY IF EXISTS users_self ON users;
DROP TABLE IF EXISTS users CASCADE;
