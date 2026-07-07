"""
RC-0001: Drill-down investigation of POST /api/v1/assessments latency.
Isolate where the 65% regression originates.
"""
import sys, os, time, gc, threading, tempfile, statistics, uuid
from pathlib import Path

SERVICES_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SERVICES_DIR))

from packages.shared import database
import os as _os

_db_fd, _db_path = tempfile.mkstemp(suffix=".sqlite", prefix="perf_drill_")
_os.close(_db_fd)
database.db_pool = database.DatabasePool(_db_path)
database.db_pool._local = threading.local()
database.db_pool.init_schema()
database.db_pool.execute("""
    CREATE TABLE IF NOT EXISTS webhook_secrets (
        webhook_id TEXT PRIMARY KEY, secret_hash TEXT NOT NULL
    )
""")

db = database.db_pool
db.execute("INSERT OR IGNORE INTO users (id, email, password_hash, name, role) VALUES ('u1','a@t.com','h','Admin','admin')")
db.execute("INSERT OR IGNORE INTO organizations (id, name, slug, owner_id) VALUES ('org1','TestOrg','testorg','u1')")
db.execute("INSERT OR IGNORE INTO tenants (id, org_id, name, slug) VALUES ('ten1','org1','Tenant','tenant')")
for i in range(50):
    db.execute(
        "INSERT OR IGNORE INTO targets (id, tenant_id, org_id, name, type, provider, status, created_by) VALUES (?,?,?,?,?,?,?,?)",
        (f"t{i}", "ten1", "org1", f"Target-{i}", "api_endpoint", "openai", "REGISTERED", "u1")
    )

from api.auth import create_api_key, validate_api_key
key_result = create_api_key(name="drill-key", tier="enterprise", org_id="org1", expires_in_days=365)
api_key = key_result["secret"]
auth_headers = {"X-API-Key": api_key, "X-API-Version": "1"}

from fastapi.testclient import TestClient
from api.main import app as api_app
from api.rate_limiter import ApiKeyRateLimiter
api_app.state.rate_limiter = ApiKeyRateLimiter()
client = TestClient(api_app)

# Warmup
for _ in range(20):
    try:
        client.post("/api/v1/assessments", json={"target_id": "t1", "modules": ["SD-PTI"]}, headers=auth_headers)
    except:
        pass

print("=" * 70)
print("DRILL-DOWN: POST /api/v1/assessments — 200-sample analysis")
print("=" * 70)

samples = []
errors = 0
status_codes = {}

for i in range(200):
    t0 = time.perf_counter()
    try:
        resp = client.post("/api/v1/assessments", json={"target_id": "t1", "modules": ["SD-PTI"]}, headers=auth_headers)
        elapsed = (time.perf_counter() - t0) * 1000
        samples.append(elapsed)
        sc = resp.status_code
        status_codes[sc] = status_codes.get(sc, 0) + 1
    except Exception as e:
        errors += 1

s = sorted(samples)
print(f"\n  Samples:       {len(samples)}")
print(f"  Errors:        {errors}")
print(f"  Status codes:  {status_codes}")
print(f"  p50:           {s[len(s)//2]:.2f} ms")
print(f"  p95:           {s[int(len(s)*0.95)]:.2f} ms")
print(f"  p99:           {s[int(len(s)*0.99)]:.2f} ms")
print(f"  avg:           {statistics.mean(s):.2f} ms")
print(f"  min:           {min(s):.2f} ms")
print(f"  max:           {max(s):.2f} ms")
print(f"  stdev:         {statistics.stdev(s):.2f} ms")

# Now measure each component of the endpoint separately
print("\n" + "=" * 70)
print("COMPONENT BREAKDOWN")
print("=" * 70)

# 1. API key validation
samples_auth = []
for _ in range(50):
    t0 = time.perf_counter()
    validate_api_key_headers = {"x-api-key": api_key, "x-api-version": "1"}
    _ = db.fetch_one("SELECT * FROM api_keys WHERE key_hash = ?", ("setup",))
    from api.auth import _hash_key
    key_hash = _hash_key(api_key)
    row = db.fetch_one("SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,))
    elapsed = (time.perf_counter() - t0) * 1000
    samples_auth.append(elapsed)
print(f"  Key hash + DB lookup:  avg={statistics.mean(samples_auth):.3f}ms  p50={sorted(samples_auth)[len(samples_auth)//2]:.3f}ms")

# 2. Target verification query
samples_target = []
for _ in range(50):
    t0 = time.perf_counter()
    target = db.fetch_one("SELECT id, name FROM targets WHERE id = ? AND org_id = ?", ("t1", "org1"))
    elapsed = (time.perf_counter() - t0) * 1000
    samples_target.append(elapsed)
print(f"  Target verify query:   avg={statistics.mean(samples_target):.3f}ms  p50={sorted(samples_target)[len(samples_target)//2]:.3f}ms")

# 3. Assessment INSERT
from packages.shared.validation import sanitize_string
samples_insert = []
for _ in range(50):
    assessment_id = str(uuid.uuid4())
    mission_id = f"AISP-MISSION-{uuid.uuid4().hex[:8].upper()}"
    t0 = time.perf_counter()
    db.execute(
        """INSERT INTO assessments
           (id, mission_id, target_id, org_id, status, modules, findings, evidence_refs, notes, priority, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (assessment_id, mission_id, "t1", "org1", "QUEUED", '["SD-PTI"]', '[]', '[]', '', 5, key_result["api_key"]["id"]),
    )
    elapsed = (time.perf_counter() - t0) * 1000
    samples_insert.append(elapsed)
print(f"  Assessment INSERT:     avg={statistics.mean(samples_insert):.3f}ms  p50={sorted(samples_insert)[len(samples_insert)//2]:.3f}ms")

# 4. Full FastAPI request overhead (minimal endpoint)
samples_minimal = []
for _ in range(50):
    t0 = time.perf_counter()
    client.get("/health")
    elapsed = (time.perf_counter() - t0) * 1000
    samples_minimal.append(elapsed)
print(f"  GET /health (overhead): avg={statistics.mean(samples_minimal):.3f}ms  p50={sorted(samples_minimal)[len(samples_minimal)//2]:.3f}ms")

# 5. The response serialization (Pydantic)
samples_serialize = []
for _ in range(50):
    t0 = time.perf_counter()
    # Do what the endpoint does: create the response dict
    created = db.fetch_one("SELECT * FROM targets WHERE id = ?", ("t1",))
    elapsed = (time.perf_counter() - t0) * 1000
    samples_serialize.append(elapsed)
print(f"  DB fetch for response:  avg={statistics.mean(samples_serialize):.3f}ms  p50={sorted(samples_serialize)[len(samples_serialize)//2]:.3f}ms")

print("\n" + "=" * 70)
print("ANALYSIS")
print("=" * 70)
sum_components = (statistics.mean(samples_auth) + 
                   statistics.mean(samples_target) + 
                   statistics.mean(samples_insert) + 
                   statistics.mean(samples_serialize))
print(f"  Sum of measured components: {sum_components:.2f} ms")
print(f"  Actual endpoint avg:        {statistics.mean(samples):.2f} ms")
print(f"  Unexplained overhead:       {statistics.mean(samples) - sum_components:.2f} ms")
print(f"  (incl. Pydantic validation, schema serialization, middleware)")
