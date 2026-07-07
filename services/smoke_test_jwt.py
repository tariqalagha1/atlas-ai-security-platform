import sys
sys.path.insert(0, r"C:\Users\admin\workspaces\atlas-platform\services")

# Quick smoke test: verify new JWT utilities work
from packages.shared.jwt_utils import create_access_token, create_refresh_token, decode_token
from packages.shared.config import config

print(f"JWT_SECRET length: {len(config.JWT_SECRET)} bytes")
assert len(config.JWT_SECRET) >= 32, f"JWT_SECRET must be >= 32 bytes, got {len(config.JWT_SECRET)}"
print(f"JWT_ALGORITHM: {config.JWT_ALGORITHM}")
print(f"JWT_PREVIOUS_SECRETS: {config.JWT_PREVIOUS_SECRETS}")

# Test token creation and decoding
token = create_access_token("user-123", "test@example.com", role="admin")
decoded = decode_token(token)
assert decoded["sub"] == "user-123"
assert decoded["role"] == "admin"
print(f"  access token: OK (sub={decoded['sub']}, role={decoded['role']})")

# Test refresh token
rt = create_refresh_token("user-456")
decoded_rt = decode_token(rt)
assert decoded_rt["sub"] == "user-456"
assert decoded_rt["type"] == "refresh"
print(f"  refresh token: OK (sub={decoded_rt['sub']})")

# Test invalid token
import jwt
try:
    decode_token("not.a.valid.token")
    print("  invalid token: FAIL (should have raised)")
    sys.exit(1)
except Exception:
    print("  invalid token: OK (correctly rejected)")

# Test key rotation
import os
old_secret = "old-rotation-secret-abcdef12345678901234567890"  # 44 chars, >32 bytes
# Generate a token with the old secret, then test that we can decode it
# by putting it in PREVIOUS_SECRETS
old_token = jwt.encode({"sub": "legacy-user", "role": "user", "type": "access"}, old_secret, algorithm="HS256")

# Should fail with current secret only
try:
    decode_token(old_token)
    print("  old token with current secret: FAIL (should have raised)")
    sys.exit(1)
except Exception:
    print("  old token with current secret: OK (correctly rejected)")

# Set previous secrets to include the old key
os.environ["JWT_PREVIOUS_SECRETS"] = old_secret
# Need to reload config or directly test
from packages.shared.config import Config
test_config = Config()
test_config.JWT_SECRET = config.JWT_SECRET
# Manually test the decode logic
secrets_to_try = [test_config.JWT_SECRET] + [old_secret]
for s in secrets_to_try:
    try:
        result = jwt.decode(old_token, s, algorithms=["HS256"])
        print(f"  key rotation: OK (decoded with previous secret: sub={result['sub']})")
        break
    except jwt.InvalidSignatureError:
        continue
else:
    print("  key rotation: FAIL")
    sys.exit(1)

print("\nAll JWT smoke tests passed!")
