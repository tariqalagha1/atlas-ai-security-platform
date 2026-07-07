"""Per-API-key tiered rate limiter.

Tiers:
  - free:       100 requests/minute
  - pro:        1,000 requests/minute
  - enterprise: unlimited
"""

import time
from collections import defaultdict

TIER_LIMITS = {
    "free": 100,
    "pro": 1000,
    "enterprise": -1,  # unlimited
}


class ApiKeyRateLimiter:
    """Token-bucket rate limiter keyed by API key ID."""

    def __init__(self, default_max: int = 100, window_seconds: int = 60):
        self.default_max = default_max
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)

    def _get_limit(self, tier: str) -> int:
        return TIER_LIMITS.get(tier, self.default_max)

    def is_allowed(self, key_id: str, tier: str = "free") -> tuple[bool, int, int, float]:
        """Check if a request is allowed.

        Args:
            key_id: The API key ID
            tier: The tier for rate limiting

        Returns:
            (allowed, limit, remaining, reset_at_timestamp)
        """
        limit = self._get_limit(tier)
        if limit == -1:
            # Enterprise: unlimited
            return True, -1, -1, 0.0

        now = time.time()
        window_start = now - self.window_seconds

        bucket = self._buckets[key_id]
        self._buckets[key_id] = [t for t in bucket if t > window_start]

        current = len(self._buckets[key_id])
        remaining = max(0, limit - current)

        if current >= limit:
            # Calculate reset time
            oldest = self._buckets[key_id][0] if self._buckets[key_id] else now
            reset_at = oldest + self.window_seconds
            return False, limit, 0, reset_at

        self._buckets[key_id].append(now)
        return True, limit, remaining - 1, now + self.window_seconds

    def get_status(self, key_id: str, tier: str = "free") -> dict:
        """Get current rate limit status without consuming a request."""
        limit = self._get_limit(tier)
        if limit == -1:
            return {
                "tier": tier,
                "limit_per_minute": -1,
                "remaining": -1,
                "reset_at": "unlimited",
            }

        now = time.time()
        window_start = now - self.window_seconds

        bucket = self._buckets[key_id]
        current = len([t for t in bucket if t > window_start])
        remaining = max(0, limit - current)

        oldest = sorted([t for t in bucket if t > window_start])[0] if current > 0 else now
        reset_at = oldest + self.window_seconds

        return {
            "tier": tier,
            "limit_per_minute": limit,
            "remaining": remaining,
            "reset_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(reset_at)),
        }

    def reset(self, key_id: str | None = None):
        """Reset rate limit for a key or all keys."""
        if key_id:
            self._buckets.pop(key_id, None)
        else:
            self._buckets.clear()
