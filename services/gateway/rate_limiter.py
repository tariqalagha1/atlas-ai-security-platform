"""Token-bucket rate limiter."""

import time
from collections import defaultdict


class RateLimiter:
    """Simple in-memory token-bucket rate limiter."""

    def __init__(self, max_requests: int = 100, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str) -> bool:
        """Check if a request from the given key is allowed.

        Returns True if allowed, False if rate limit exceeded.
        """
        now = time.time()
        window_start = now - self.window_seconds

        # Remove expired entries
        bucket = self._buckets[key]
        self._buckets[key] = [t for t in bucket if t > window_start]

        if len(self._buckets[key]) >= self.max_requests:
            return False

        self._buckets[key].append(now)
        return True

    def reset(self, key: str | None = None):
        """Reset rate limit for a key, or all keys if None."""
        if key:
            self._buckets.pop(key, None)
        else:
            self._buckets.clear()
