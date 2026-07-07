"""Measure module import startup times."""
import time, sys
from pathlib import Path

_services_dir = Path(__file__).resolve().parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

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

print("=" * 70)
print("AISP-014: Module Import Startup Times")
print("=" * 70)

total_time = 0
for mod in modules:
    t0 = time.perf_counter()
    __import__(mod)
    elapsed = time.perf_counter() - t0
    total_time += elapsed
    print(f"  {mod:<45} {elapsed*1000:8.2f} ms")

print(f"  {'TOTAL (cumulative)':<45} {total_time*1000:8.2f} ms")
print(f"  {'Average per module':<45} {total_time*1000/len(modules):8.2f} ms")
print()

# Now measure FastAPI app creation (which triggers lifespan/DB init)
print("=" * 70)
print("AISP-014: FastAPI App Creation Time (lifespan includes DB init)")
print("=" * 70)

# API service
t0 = time.perf_counter()
from api.main import app as api_app
elapsed_api = time.perf_counter() - t0
print(f"  api.main app creation:          {elapsed_api*1000:8.2f} ms")

# Assessment service
t0 = time.perf_counter()
from assessment.main import app as assessment_app
elapsed_assess = time.perf_counter() - t0
print(f"  assessment.main app creation:   {elapsed_assess*1000:8.2f} ms")

# Evidence service
t0 = time.perf_counter()
from evidence.main import app as evidence_app
elapsed_ev = time.perf_counter() - t0
print(f"  evidence.main app creation:     {elapsed_ev*1000:8.2f} ms")

# Security service
t0 = time.perf_counter()
from security.main import app as security_app
elapsed_sec = time.perf_counter() - t0
print(f"  security.main app creation:     {elapsed_sec*1000:8.2f} ms")

# Monitoring service
t0 = time.perf_counter()
from monitoring.main import app as monitoring_app
elapsed_mon = time.perf_counter() - t0
print(f"  monitoring.main app creation:   {elapsed_mon*1000:8.2f} ms")

print()
print(f"  TOTAL all services:             {(elapsed_api+elapsed_assess+elapsed_ev+elapsed_sec+elapsed_mon)*1000:8.2f} ms")
