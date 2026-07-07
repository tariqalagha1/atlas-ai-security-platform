-- BOOTSTRAP: 000_bootstrap
-- Extensions and helper functions required by all subsequent migrations
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- UUID v7 generator function (time-ordered UUIDs for better index locality)
CREATE OR REPLACE FUNCTION uuid_v7() RETURNS uuid AS $$
DECLARE
  ts_ms bigint := (extract(epoch FROM clock_timestamp()) * 1000)::bigint;
  ts_hex text := lpad(to_hex(ts_ms), 12, '0');
  rand_hex text := substring(encode(gen_random_bytes(10), 'hex') FROM 1 FOR 20);
BEGIN
  RETURN (ts_hex || rand_hex)::uuid;
END;
$$ LANGUAGE plpgsql VOLATILE;

-- Auto-update updated_at column
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
