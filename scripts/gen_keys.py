#!/usr/bin/env python3
"""Generate secure random keys for production deployment."""
import secrets

keys = {
    'JWT_SECRET': secrets.token_hex(64),
    'DB_PASSWORD': secrets.token_hex(32),
    'WEBHOOK_SECRET': secrets.token_hex(32),
    'REDIS_PASSWORD': secrets.token_hex(24),
    'VAULT_DEV_TOKEN': secrets.token_hex(32),
    'GRAFANA_PASSWORD': secrets.token_hex(24),
    'API_ENCRYPTION_KEY': secrets.token_hex(32),
}

for k, v in sorted(keys.items()):
    print(f'{k}={v}')
