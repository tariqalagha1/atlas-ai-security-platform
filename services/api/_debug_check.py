"""Debug: check that webhook_secrets has the secret column."""
import tempfile, os, threading, time

_db_fd, _db_path = tempfile.mkstemp(suffix='.sqlite', prefix='test_debug_')
from packages.shared import database
database.db_pool.db_path = _db_path
database.db_pool._local = threading.local()
database.db_pool.init_schema()

# Add secret column (same as test setup)
database.db_pool.execute("""
    CREATE TABLE IF NOT EXISTS webhook_secrets (
        webhook_id TEXT PRIMARY KEY,
        secret_hash TEXT NOT NULL,
        secret TEXT NOT NULL DEFAULT ''
    )
""")
try:
    database.db_pool.execute(
        "ALTER TABLE webhook_secrets ADD COLUMN secret TEXT NOT NULL DEFAULT ''"
    )
except Exception:
    pass

# Check columns
cols = database.db_pool.fetch_all('PRAGMA table_info(webhook_secrets)')
print('Columns:', [dict(c)['name'] for c in cols])

# Register a webhook
from api.webhooks import register_webhook, deliver_event
wh = register_webhook('test', 'https://example.com/hook', ['assessment.completed'], 'org-x', secret='mysecret')
print(f'Webhook ID: {wh["id"]}')

# Check stored secret
row = database.db_pool.fetch_one('SELECT * FROM webhook_secrets WHERE webhook_id = ?', (wh['id'],))
d = dict(row)
print(f'Stored: secret_hash={d["secret_hash"][:16]}..., secret={d["secret"]}')

# Test _deliver_single directly (synchronously, to see errors)
from api.webhooks import _deliver_single
try:
    _deliver_single(wh, 'assessment.completed', {'test': True})
except Exception as e:
    print(f'ERROR in _deliver_single: {e}')

time.sleep(1)

rows = database.db_pool.fetch_all('SELECT * FROM webhook_deliveries WHERE webhook_id = ?', (wh['id'],))
print(f'Deliveries: {len(rows)}')
for r in rows:
    d = dict(r)
    print(f'  status={d["status"]}, error={d.get("error_message", "")}, attempts={d["attempt_count"]}')

os.close(_db_fd)
os.unlink(_db_path)
print('DONE')
