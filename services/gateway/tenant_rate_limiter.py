"""Per-tenant rate limiter for the API Gateway.

Extension of the base RateLimiter that supports:
  - Per-tenant rate limits (configurable by tier: free, pro, enterprise)
  - Per-user rate limits
  - Global rate limits
"""

import time
from collections import defaultdict


class TenantRateLimiter:
    """Rate limiter with tenant-aware bucketing.

    Each tenant gets its own token bucket with configurable limits.
    """

    # Default limits by tier (requests per window)
    TIER_LIMITS = {
        "free": 100,
        "pro": 1000,
        "enterprise": 10000,
        "admin": 10000,
    }

    def __init__(
        self,
        default_max_requests: int = 100,
        window_seconds: int = 60,
    ):
        self.default_max = default_max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)
        self._tenant_tiers: dict[str, str] = {}  # tenant_id → tier

    def set_tenant_tier(self, tenant_id: str, tier: str):
        """Configure a tenant's tier for rate limiting."""
        self._tenant_tiers[tenant_id] = tier

    def get_tenant_limit(self, tenant_id: str) -> int:
        """Get the rate limit for a specific tenant."""
        tier = self._tenant_tiers.get(tenant_id, "free")
        return self.TIER_LIMITS.get(tier, self.default_max)

    def is_allowed(self, key: str, tenant_id: str = "") -> bool:
        """Check if a request is allowed.

        Args:
            key: Combined identifier (e.g., "tenant:user" or "ip")
            tenant_id: Optional tenant ID for tenant-specific limits

        Returns True if allowed.
        """
        now = time.time()
        window_start = now - self.window_seconds

        # Per-tenant bucket
        if tenant_id:
            tenant_key = f"tenant:{tenant_id}"
            tenant_limit = self.get_tenant_limit(tenant_id)
            tenant_bucket = self._buckets[tenant_key]
            self._buckets[tenant_key] = [t for t in tenant_bucket if t > window_start]
            if len(self._buckets[tenant_key]) >= tenant_limit:
                return False

        # Per-key bucket (user or IP)
        bucket = self._buckets[key]
        self._buckets[key] = [t for t in bucket if t > window_start]

        if len(self._buckets[key]) >= self.default_max:
            return False

        # Record the request in both buckets
        self._buckets[key].append(now)
        if tenant_id:
            self._buckets[f"tenant:{tenant_id}"].append(now)

        return True

    def reset(self, key: str | None = None):
        """Reset rate limit for a key, or all if None."""
        if key:
            self._buckets.pop(key, None)
        else:
            self._buckets.clear()
            self._tenant_tiers.clear()
