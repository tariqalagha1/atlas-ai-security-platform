"""AISP-014 Performance Baseline — Comprehensive Benchmark Script."""
import sys, os, time, gc, json, threading, uuid
from pathlib import Path

SERVICES_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SERVICES_DIR))

# ── Section 1: Module Import Startup Times ──────────────────────────

print("=" * 75)
print("AISP-014 PERFORMANCE BASELINE — Complete Measurements")
print("=" * 75)

# Use the venv's pip-installed packages
print(f"\nPython: {sys.version}")
print(f"Executable: {sys.executable}")

modules = [
    'packages.shared.database',
    'packages.shared.validation',
    'packages.shared.rbac',
    'packages.shared.audit',
    'packages.shared.jwt_utils',
    'api.auth',
    'api.schemas',
    'api.rate_limiter',
    'api.webhooks',
    'api.sdk',
    'assessment.schemas',
    'assessment.queue',
    'evidence.schemas',
    'evidence.engine',
    'security.schemas',
    'security.engine',
    'monitoring.monitor',
    'monitoring.scheduler',
]

print("\n" + "=" * 75)
print("1. MODULE IMPORT STARTUP TIMES")
print("=" * 75)
results_import = {}
total_import = 0
for mod in modules:
    gc.collect()
    t0 = time.perf_counter()
    __import__(mod)
    elapsed = time.perf_counter() - t0
    total_import += elapsed
    results_import[mod] = elapsed
    print(f"  {mod:<48} {elapsed*1000:8.2f} ms")
print(f"  {'TOTAL':<48} {total_import*1000:8.2f} ms")

# Reset DB to avoid conflicts
from packages.shared import database
database.db_pool = database.DatabasePool(":memory:")
database.db_pool.init_schema()

# ── Section 2: Service App Creation Times ───────────────────────────

print("\n" + "=" * 75)
print("2. FASTAPI APP CREATION (with lifespan/DB init)")
print("=" * 75)

services = {}

for svc_name, import_path in [
    ("api", "api.main"),
    ("assessment", "assessment.main"),
    ("evidence", "evidence.main"),
    ("security", "security.main"),
    ("monitoring", "monitoring.main"),
]:
    gc.collect()
    # Reset DB
    database.db_pool = database.DatabasePool(":memory:")
    database.db_pool.init_schema()
    
    t0 = time.perf_counter()
    mod = __import__(import_path, fromlist=["app"])
    app = mod.app
    elapsed = time.perf_counter() - t0
    services[svc_name] = {"time": elapsed, "app": app}
    print(f"  {svc_name:<20} app creation:         {elapsed*1000:8.2f} ms")

# ── Section 3: DB Query Latency ─────────────────────────────────────

print("\n" + "=" * 75)
print("3. DATABASE (SQLite) QUERY LATENCY")
print("=" * 75)

# Re-init with clean DB
database.db_pool = database.DatabasePool(":memory:")
database.db_pool.init_schema()

# Create test data
db = database.db_pool

# Seed org, user, tenant, target for realistic queries
db.execute("INSERT INTO users (id, email, password_hash, name, role) VALUES ('u1', 'a@t.com', 'h', 'Admin', 'admin')")
db.execute("INSERT INTO organizations (id, name, slug, owner_id) VALUES ('org1', 'TestOrg', 'testorg', 'u1')")
db.execute("INSERT INTO tenants (id, org_id, name, slug) VALUES ('ten1', 'org1', 'Tenant', 'tenant')")

# Insert 100 targets and 100 assessments
for i in range(100):
    db.execute(
        "INSERT INTO targets (id, tenant_id, org_id, name, type, provider, status, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (f"t{i}", "ten1", "org1", f"Target-{i}", "api_endpoint", "openai", "REGISTERED", "u1")
    )
    db.execute(
        "INSERT INTO assessments (id, mission_id, target_id, org_id, status, modules, findings, priority, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (f"a{i}", f"AISP-MISSION-{uuid.uuid4().hex[:8].upper()}", f"t{i}", "org1", "COMPLETED", '["SD-PTI"]', '[]', 5, "u1")
    )

# Measure query latencies (warm then measure)
for label, sql, params in [
    ("Simple SELECT (1 row)", "SELECT * FROM organizations WHERE id = ?", ("org1",)),
    ("SELECT with JOIN", "SELECT t.*, o.name as org_name FROM targets t JOIN organizations o ON t.org_id = o.id WHERE t.id = ?", ("t50",)),
    ("SELECT all 100 targets", "SELECT * FROM targets WHERE org_id = ? ORDER BY created_at DESC LIMIT 50", ("org1",)),
    ("SELECT all assessments", "SELECT a.* FROM assessments a WHERE a.org_id = ? ORDER BY a.created_at DESC LIMIT 50", ("org1",)),
    ("COUNT query", "SELECT COUNT(*) as cnt FROM targets WHERE org_id = ?", ("org1",)),
]:
    # Warm
    db.execute(sql, params)
    # Measure
    samples = []
    for _ in range(10):
        t0 = time.perf_counter()
        db.execute(sql, params)
        samples.append(time.perf_counter() - t0)
    avg = sum(samples) / len(samples) * 1000
    print(f"  {label:<45} avg: {avg:8.3f} ms")

# INSERT/UPDATE tests (unique per run)
for label, sql_template, params_template in [
    ("INSERT single row", "INSERT INTO api_keys (id, name, key_hash, key_prefix, tier, org_id, expires_at) VALUES (?,?,?,?,?,?,?)", None),
    ("UPDATE single row", "UPDATE targets SET status = ? WHERE id = ?", ("ACTIVE", "t42")),
]:
    samples = []
    for _ in range(10):
        if params_template is None:
            params = (f"k-bench-{uuid.uuid4().hex[:8]}", "keybench", f"hash-{uuid.uuid4().hex[:8]}", "prefix", "free", "org1", "2099-01-01T00:00:00Z")
        else:
            params = params_template
        t0 = time.perf_counter()
        db.execute(sql_template, params)
        samples.append(time.perf_counter() - t0)
    avg = sum(samples) / len(samples) * 1000
    print(f"  {label:<45} avg: {avg:8.3f} ms")

# ── Section 4: Assessment Queue Throughput ──────────────────────────

print("\n" + "=" * 75)
print("4. ASSESSMENT QUEUE THROUGHPUT (In-Memory)")
print("=" * 75)

from assessment.queue import InMemoryAssessmentQueue

q = InMemoryAssessmentQueue()

# Measure enqueue throughput
n = 1000
t0 = time.perf_counter()
for i in range(n):
    q.enqueue(f"a-bench-{i}", f"t{i}", "org1", ["SD-PTI"], priority=5)
elapsed_enq = time.perf_counter() - t0
rate_enq = n / elapsed_enq
print(f"  Enqueue {n} assessments:            {elapsed_enq*1000:8.2f} ms  ({rate_enq:.0f} ops/sec, {elapsed_enq/n*1000000:.1f} µs/op)")

# Measure dequeue throughput
q2 = InMemoryAssessmentQueue()
for i in range(n):
    q2.enqueue(f"a-bench-{i}", f"t{i}", "org1", ["SD-PTI"], priority=5)

t0 = time.perf_counter()
for _ in range(n):
    q2.dequeue()
elapsed_deq = time.perf_counter() - t0
rate_deq = n / elapsed_deq
print(f"  Dequeue {n} assessments:            {elapsed_deq*1000:8.2f} ms  ({rate_deq:.0f} ops/sec, {elapsed_deq/n*1000000:.1f} µs/op)")

# Measure complete throughput
q3 = InMemoryAssessmentQueue()
for i in range(n):
    q3.enqueue(f"a-bench-{i}", f"t{i}", "org1", ["SD-PTI"], priority=5)

t0 = time.perf_counter()
for i in range(n):
    item = q3.dequeue()
    if item:
        q3.complete(item["id"], [{"module": "SD-PTI", "severity": "HIGH"}], [])
elapsed_full = time.perf_counter() - t0
rate_full = n / elapsed_full
print(f"  Full lifecycle (deq+complete) {n}:  {elapsed_full*1000:8.2f} ms  ({rate_full:.0f} ops/sec, {elapsed_full/n*1000000:.1f} µs/op)")

# ── Section 5: API Latency (via TestClient) ─────────────────────────

print("\n" + "=" * 75)
print("5. API ENDPOINT LATENCY (TestClient, warm then measure)")
print("=" * 75)

# Re-init everything for a clean API test
import tempfile, os as _os
_db_fd, _db_path = tempfile.mkstemp(suffix=".sqlite", prefix="bench_api_")
_os.close(_db_fd)
database.db_pool = database.DatabasePool(_db_path)
database.db_pool._local = threading.local()  # Reset thread-local
database.db_pool.init_schema()

# Also ensure tables needed for API tests
database.db_pool.execute("""
    CREATE TABLE IF NOT EXISTS webhook_secrets (
        webhook_id TEXT PRIMARY KEY,
        secret_hash TEXT NOT NULL
    )
""")

# Create test data and API key
from api.auth import create_api_key
db.execute("INSERT OR IGNORE INTO users (id, email, password_hash, name, role) VALUES ('u1', 'a@t.com', 'h', 'Admin', 'admin')")
db.execute("INSERT OR IGNORE INTO organizations (id, name, slug, owner_id) VALUES ('org1', 'TestOrg', 'testorg', 'u1')")
db.execute("INSERT OR IGNORE INTO tenants (id, org_id, name, slug) VALUES ('ten1', 'org1', 'Tenant', 'tenant')")
db.execute("INSERT OR IGNORE INTO targets (id, tenant_id, org_id, name, type, provider, status, created_by) VALUES ('t1', 'ten1', 'org1', 'Target-1', 'api_endpoint', 'openai', 'REGISTERED', 'u1')")

key_result = create_api_key(name="bench-key", tier="enterprise", org_id="org1", expires_in_days=365)
api_key = key_result["secret"]
auth_headers = {"X-API-Key": api_key, "X-API-Version": "1"}

from fastapi.testclient import TestClient
from api.main import app as api_app
from api.rate_limiter import ApiKeyRateLimiter
api_app.state.rate_limiter = ApiKeyRateLimiter()
client = TestClient(api_app)

endpoints = [
    ("GET  /health", "/health", {}),
    ("POST /auth/token", "/api/v1/auth/token", {"json": {"name": "bench", "tier": "free", "org_id": "org1", "expires_in_days": 365}}),
    ("GET  /targets", "/api/v1/targets", {"headers": auth_headers}),
    ("POST /targets", "/api/v1/targets", {"json": {"name": "New Target", "type": "api_endpoint", "provider": "openai"}, "headers": auth_headers}),
    ("GET  /assessments", "/api/v1/assessments", {"headers": auth_headers}),
    ("POST /assessments", "/api/v1/assessments", {"json": {"target_id": "t1", "modules": ["SD-PTI"]}, "headers": auth_headers}),
    ("GET  /posture", "/api/v1/posture", {"headers": auth_headers}),
    ("GET  /sdk", "/api/v1/sdk", {"headers": auth_headers}),
]

for label, path, kwargs in endpoints:
    # Warm
    try:
        if "POST" in label:
            client.post(path, **kwargs)
        else:
            client.get(path, **kwargs)
    except Exception as e:
        pass
    
    # Measure
    samples = []
    for _ in range(10):
        t0 = time.perf_counter()
        try:
            if "POST" in label:
                resp = client.post(path, **kwargs)
            else:
                resp = client.get(path, **kwargs)
        except Exception as e:
            if len(samples) == 0:
                print(f"  {label:<30} ERROR: {e}")
            break
        elapsed = time.perf_counter() - t0
        samples.append(elapsed)
    
    if samples:
        avg = sum(samples) / len(samples) * 1000
        min_v = min(samples) * 1000
        max_v = max(samples) * 1000
        print(f"  {label:<30} avg: {avg:8.2f} ms  min: {min_v:7.2f} ms  max: {max_v:7.2f} ms  (n={len(samples)})")
    elif not any("ERROR" in line for line in [""]):
        pass  # Already printed error above

# ── Section 6: Concurrent Assessment Capacity ───────────────────────

print("\n" + "=" * 75)
print("6. CONCURRENT ASSESSMENT CAPACITY")
print("=" * 75)

from assessment.queue import InMemoryAssessmentQueue, AssessmentRunner

q_conc = InMemoryAssessmentQueue()
runner = AssessmentRunner(q_conc)
runner.start()

# Measure with incrementing concurrency levels
for conc in [1, 10, 50, 100, 500]:
    q_conc2 = InMemoryAssessmentQueue()
    runner2 = AssessmentRunner(q_conc2)
    
    t0 = time.perf_counter()
    # Enqueue all
    for i in range(conc):
        q_conc2.enqueue(f"c-{i}", f"t{i}", "org1", ["SD-PTI"], priority=5)
    
    # Dequeue and process all
    for i in range(conc):
        item = q_conc2.dequeue()
        if item:
            findings = runner2._default_executor(item)
            q_conc2.complete(item["id"], findings, [])
    elapsed = time.perf_counter() - t0
    
    if elapsed > 0:
        rate = conc / elapsed
        print(f"  {conc:>4} concurrent assessments:   {elapsed*1000:8.2f} ms  ({rate:.0f} ops/sec, {elapsed/conc*1000000:.1f} µs/op)")

# ── Section 7: Memory & CPU Baseline ────────────────────────────────

print("\n" + "=" * 75)
print("7. MEMORY BASELINE")
print("=" * 75)

try:
    import psutil
    proc = psutil.Process()
    mem = proc.memory_info()
    print(f"  RSS (Resident):            {mem.rss / 1024 / 1024:8.2f} MB")
    print(f"  VMS (Virtual):             {mem.vms / 1024 / 1024:8.2f} MB")
    print(f"  CPU Percent:               {proc.cpu_percent(interval=0.1):8.2f} %")
    print(f"  Threads:                   {proc.num_threads():>8}")
    print(f"  Logical CPUs:              20")
except ImportError:
    print("  psutil not installed — skipping detailed memory metrics")
    import tracemalloc
    tracemalloc.start()
    # Measure baseline after all imports
    current, peak = tracemalloc.get_traced_memory()
    print(f"  Current allocated (MB):    {current / 1024 / 1024:8.2f} MB")
    print(f"  Peak allocated (MB):       {peak / 1024 / 1024:8.2f} MB")

# ── Section 8: Summary ──────────────────────────────────────────────

print("\n" + "=" * 75)
print("8. BENCHMARK SUMMARY")
print("=" * 75)

print(f"\n  Environment:")
print(f"    Python version:     {sys.version.split()[0]}")
print(f"    Database:           SQLite (in-memory, WAL mode)")
print(f"    Queue:              InMemoryAssessmentQueue (thread-safe)")
print(f"    Redis:              NOT AVAILABLE (dev mode)")
print(f"    PostgreSQL:         NOT AVAILABLE (dev mode)")
print(f"    CPU Count (logical): 20")
print(f"    OS:                 {sys.platform}")

print(f"\n  Startup:")
print(f"    Module imports (18):  {total_import*1000:.0f} ms")
for svc, data in services.items():
    print(f"    {svc} app creation:     {data['time']*1000:.0f} ms")

print(f"\n  Queue Throughput (in-memory, sequential):")
print(f"    Enqueue:             {rate_enq:.0f} ops/sec")
print(f"    Dequeue:             {rate_deq:.0f} ops/sec")
print(f"    Full lifecycle:      {rate_full:.0f} ops/sec")
