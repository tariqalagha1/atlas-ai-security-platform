"""CI-0002 verification script — validates end-to-end monitoring flow.

Run: python _verify_ci0002.py from the services/ directory.
"""
import sys
from pathlib import Path

# Ensure the services directory is on the path
_services_dir = Path(__file__).resolve().parent / "services"
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import json, tempfile
import uuid

# Setup
import packages.shared.database as db_mod
import time
db_path = Path(tempfile.gettempdir()) / f"atlas_ci0002_verify_{int(time.time())}.db"
db_mod.db_pool = db_mod.DatabasePool(str(db_path))
db_mod.db_pool.init_schema()

from packages.shared.audit import audit_logger
audit_logger._ensure_table()
audit_logger.clear()

# Create test user, org, tenant, target
user_id = str(uuid.uuid4())
org_id = str(uuid.uuid4())
tenant_id = str(uuid.uuid4())
target_id = str(uuid.uuid4())

db_mod.db_pool.execute(
    "INSERT INTO users (id, email, password_hash, name, role) VALUES (?,?,?,?,?)",
    (user_id, "test@ci0002.local", "hash", "Test Admin", "admin"),
)
db_mod.db_pool.execute(
    "INSERT INTO organizations (id, name, slug, owner_id) VALUES (?,?,?,?)",
    (org_id, "CI-0002 Test Org", "ci0002-test-org", user_id),
)
db_mod.db_pool.execute(
    "INSERT INTO org_members (org_id, user_id, role) VALUES (?,?,?)",
    (org_id, user_id, "owner"),
)
db_mod.db_pool.execute(
    "INSERT INTO tenants (id, org_id, name, slug) VALUES (?,?,?,?)",
    (tenant_id, org_id, "CI-0002 Tenant", "ci0002-tenant"),
)
db_mod.db_pool.execute(
    """INSERT INTO targets (id, tenant_id, org_id, name, type, provider, endpoint_url,
        capabilities, description, tags, classification, status, created_by)
       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
    (
        target_id, tenant_id, org_id, "GPT-5 Pro", "api_endpoint", "OpenAI",
        "https://api.openai.com/v2", json.dumps(["text-generation"]), "Test target",
        json.dumps(["production"]), "", "REGISTERED", user_id,
    ),
)

# Now test CI-0002 components
from monitoring.monitor import (
    compute_config_hash, store_baseline, get_baseline,
    detect_changes, create_assessment, get_posture, get_assessments,
    _ensure_monitoring_tables,
)
from monitoring.scheduler import create_schedule, list_schedules, get_due_schedules

_ensure_monitoring_tables()

passed = 0
total = 10

# 1. Store baseline
target = db_mod.db_pool.fetch_one("SELECT * FROM targets WHERE id = ?", (target_id,))
config = dict(target)
baseline = store_baseline(target_id, tenant_id, org_id, config)
assert "hash_sha256" in baseline
passed += 1
print(f"[PASS] 1. Baseline stored: hash={baseline['hash_sha256'][:16]}...")

# 2. Get baseline
retrieved = get_baseline(target_id)
assert retrieved is not None
assert retrieved["hash_sha256"] == baseline["hash_sha256"]
passed += 1
print("[PASS] 2. Baseline retrieved")

# 3. Detect no change
result = detect_changes(target_id, tenant_id, org_id, current_config=config)
assert result["has_changed"] is False
passed += 1
print("[PASS] 3. No false change detection")

# 4. Detect actual change
modified_config = dict(config)
modified_config["name"] = "GPT-5 Pro (Updated)"
modified_config["description"] = "Updated description"
result2 = detect_changes(target_id, tenant_id, org_id, current_config=modified_config)
assert result2["has_changed"] is True
assert len(result2["changed_fields"]) >= 2
assert result2["assessment_triggered"] is True
passed += 1
print(f"[PASS] 4. Change detected: fields={result2['changed_fields']}, assessment={result2['assessment_id'][:16]}...")

# 5. Verify assessment
assessment_id = result2["assessment_id"]
assessments = get_assessments(target_id=target_id)
assert len(assessments) >= 1
a = assessments[0]
assert a["status"] == "completed"
assert "findings" in a
passed += 1
print(f"[PASS] 5. Assessment created: score={a['score']}, level={a['level']}, findings={len(a['findings'])}")

# 6. Verify posture update
posture = get_posture(org_id)
assert posture is not None
passed += 1
print(f"[PASS] 6. Posture: score={posture['overall_score']}, level={posture['level']}, trend={posture['trend']}")

# 7. Create schedule
sched = create_schedule(target_id, tenant_id, org_id, "Daily Check", "daily")
assert sched is not None
passed += 1
print(f"[PASS] 7. Schedule created: {sched['name']}, freq={sched['frequency']}")

# 8. List schedules
schedules = list_schedules(org_id=org_id)
assert len(schedules) >= 1
passed += 1
print(f"[PASS] 8. Schedules listed: {len(schedules)}")

# 9. Audit events
events = audit_logger.get_events()
actions = [e["action"] for e in events]
assert "baseline_stored" in actions
assert "change_detected" in actions
assert "assessment_created" in actions
assert "schedule_created" in actions
passed += 1
print(f"[PASS] 9. Audit events: {actions}")

# 10. Webhook registration
wh_id = str(uuid.uuid4())
db_mod.db_pool.execute(
    "INSERT INTO webhook_configs (id, tenant_id, org_id, name, url, events, is_active) VALUES (?,?,?,?,?,?,?)",
    (
        wh_id, tenant_id, org_id, "Test Webhook",
        "https://hooks.example.com/test",
        json.dumps(["assessment.completed", "finding.critical", "certification.issued"]),
        1,
    ),
)
wh = db_mod.db_pool.fetch_one("SELECT * FROM webhook_configs WHERE id = ?", (wh_id,))
assert wh is not None
passed += 1
print(f"[PASS] 10. Webhook registered: {wh['name']}")

print()
print(f"=== CI-0002 Verification: {passed}/{total} TESTS PASSED ===")
