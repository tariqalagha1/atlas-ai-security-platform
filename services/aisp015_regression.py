"""AISP-015: JWT Security Hardening — Full Regression Test Runner"""
import os
import sys
import unittest
from datetime import timedelta

sys.path.insert(0, r"C:\Users\admin\workspaces\atlas-platform\services")

import jwt
from packages.shared.jwt_utils import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_token_expiry,
)
from packages.shared.config import config

PASS = 0
FAIL = 0

def check(name, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS: {name}")
    else:
        FAIL += 1
        print(f"  FAIL: {name} -- {detail}")

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

# ── 1. Key size check ──────────────────────────────────────────
section("1. JWT_SECRET meets RFC 7518 minimum (>=32 bytes)")
key_len = len(config.JWT_SECRET.encode("utf-8"))
check("Key length >= 32 bytes", key_len >= 32, f"got {key_len} bytes")
check("Key is read from env var or secure default", 
      config.JWT_SECRET == os.getenv("JWT_SECRET", config._JWT_DEFAULT))
check("No hardcoded 31-byte dev key", 
      config.JWT_SECRET != "dev-secret-change-in-production")

# ── 2. Token creation and decoding ──────────────────────────────
section("2. Token creation and decoding")

token = create_access_token("user-123", "test@example.com", role="admin")
decoded = decode_token(token)
check("access_token: sub claim", decoded["sub"] == "user-123")
check("access_token: email claim", decoded["email"] == "test@example.com")
check("access_token: role claim", decoded["role"] == "admin")
check("access_token: type claim", decoded["type"] == "access")
check("access_token: has iat", "iat" in decoded)
check("access_token: has exp", "exp" in decoded)
check("access_token: has jti", "jti" in decoded)
check("access_token: exp > iat", decoded["exp"] > decoded["iat"])

rt = create_refresh_token("user-456")
decoded_rt = decode_token(rt)
check("refresh_token: sub claim", decoded_rt["sub"] == "user-456")
check("refresh_token: type claim", decoded_rt["type"] == "refresh")
check("refresh_token: no email", "email" not in decoded_rt)
check("refresh_token: no role", "role" not in decoded_rt)

# ── 3. Token expiry ──────────────────────────────────────────────
section("3. Token expiry")
token_5m = create_access_token("user-1", "a@b.com", expires_delta=timedelta(minutes=5))
decoded_5m = decode_token(token_5m)
check("5min token: exp - iat <= 310", decoded_5m["exp"] - decoded_5m["iat"] <= 310)

try:
    token_expired = create_access_token("user-1", "a@b.com", expires_delta=timedelta(seconds=-1))
    decode_token(token_expired)
    check("expired token rejected", False, "should have raised ExpiredSignatureError")
except jwt.ExpiredSignatureError:
    check("expired token rejected", True)

# ── 4. Invalid tokens ──────────────────────────────────────────
section("4. Invalid tokens")
try:
    decode_token("not.a.valid.token")
    check("malformed token rejected", False, "should have raised")
except Exception:
    check("malformed token rejected", True)

try:
    decode_token("")
    check("empty token rejected", False, "should have raised")
except Exception:
    check("empty token rejected", True)

# ── 5. Token uniqueness ────────────────────────────────────────
section("5. Token uniqueness (JTI)")
t1 = create_access_token("user-1", "a@b.com")
t2 = create_access_token("user-1", "a@b.com")
d1 = decode_token(t1)
d2 = decode_token(t2)
check("JTIs are unique", d1["jti"] != d2["jti"])

# ── 6. Key rotation ────────────────────────────────────────────
section("6. Key rotation (backward compatibility)")
old_secret = "old-rotation-secret-abcdef12345678901234567890"  # 44 chars, >32 bytes
old_token = jwt.encode(
    {"sub": "legacy-user", "role": "user", "type": "access"},
    old_secret, algorithm="HS256"
)

# Should fail with only current secret
try:
    # Direct decode without rotation should fail
    jwt.decode(old_token, config.JWT_SECRET, algorithms=["HS256"])
    check("old token fails with current key only", False, "should have raised")
except jwt.InvalidSignatureError:
    check("old token fails with current key only", True)

# Simulate rotation: set env var and test decode logic directly
os.environ["JWT_PREVIOUS_SECRETS"] = old_secret
# Reload both config and jwt_utils to pick up the new env var
import importlib
import packages.shared.config
import packages.shared.jwt_utils
importlib.reload(packages.shared.config)
importlib.reload(packages.shared.jwt_utils)
from packages.shared.config import config as config2
from packages.shared.jwt_utils import decode_token as decode_token2
check("previous secrets populated", old_secret in config2.JWT_PREVIOUS_SECRETS,
      f"got {config2.JWT_PREVIOUS_SECRETS}")

# Now decode_token should work with key rotation
try:
    result = decode_token2(old_token)
    check("key rotation: old token decodes", result["sub"] == "legacy-user",
          f"sub={result.get('sub')}")
except Exception as e:
    check("key rotation: old token decodes", False, str(e))

# Clean up
os.environ.pop("JWT_PREVIOUS_SECRETS", None)

# ── 7. get_token_expiry ────────────────────────────────────────
section("7. get_token_expiry utility")
from datetime import datetime, timezone
expiry_access = get_token_expiry("access")
check("get_token_expiry('access') > now", expiry_access > datetime.now(timezone.utc))
expiry_refresh = get_token_expiry("refresh")
check("refresh expiry > access expiry", expiry_refresh > expiry_access)

# ── Summary ────────────────────────────────────────────────────
section("SUMMARY")
total = PASS + FAIL
print(f"  {PASS}/{total} passed, {FAIL}/{total} failed")
if FAIL == 0:
    print("\n  ✅ ALL TESTS PASSED")
    sys.exit(0)
else:
    print(f"\n  ❌ {FAIL} TEST(S) FAILED")
    sys.exit(1)
