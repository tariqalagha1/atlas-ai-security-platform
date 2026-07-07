"""Debug: check what the login endpoint returns."""
import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import tempfile
from fastapi.testclient import TestClient

# Setup
import packages.shared.database as db_mod
db_path = Path(tempfile.gettempdir()) / "atlas_debug_login_test.db"
for ext in ["", "-wal", "-shm", "-journal"]:
    try: (db_path.parent / (db_path.name + ext)).unlink(missing_ok=True)
    except: pass
db_mod.db_pool = db_mod.DatabasePool(str(db_path))
db_mod.db_pool.init_schema()

from auth.main import app
client = TestClient(app)

# Register
reg_resp = client.post("/auth/register", json={
    "email": "admin@ci0002.test",
    "password": "AdminPass123!",
    "name": "CI-0002 Admin",
})
print(f"Register status: {reg_resp.status_code}")
print(f"Register body: {reg_resp.text[:500]}")

# Login
login_resp = client.post("/auth/login", json={
    "email": "admin@ci0002.test",
    "password": "AdminPass123!",
})
print(f"\nLogin status: {login_resp.status_code}")
print(f"Login body: {login_resp.text[:500]}")

# Check keys
data = login_resp.json()
print(f"\nKeys: {list(data.keys())}")
print(f"Contains access_token: {'access_token' in data}")
print(f"access_token: {data.get('access_token', 'MISSING')[:20] if data.get('access_token') else 'EMPTY/NONE'}...")
