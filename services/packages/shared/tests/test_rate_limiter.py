"""Tests for the Rate Limiter used in the API Gateway."""

import sys
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent.parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

import time

import pytest

from gateway.rate_limiter import RateLimiter


class TestRateLimiter:
    """Test the token-bucket rate limiter."""

    def test_allows_requests_within_limit(self):
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        for _ in range(5):
            assert limiter.is_allowed("client-1")

    def test_blocks_requests_over_limit(self):
        limiter = RateLimiter(max_requests=3, window_seconds=60)
        for _ in range(3):
            assert limiter.is_allowed("client-1")
        assert not limiter.is_allowed("client-1")

    def test_different_keys_independent(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        assert limiter.is_allowed("client-1")
        assert limiter.is_allowed("client-2")

    def test_reset_key(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        assert limiter.is_allowed("client-1")
        assert not limiter.is_allowed("client-1")
        limiter.reset("client-1")
        assert limiter.is_allowed("client-1")

    def test_reset_all(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        limiter.is_allowed("client-1")
        limiter.is_allowed("client-2")
        limiter.reset()
        assert limiter.is_allowed("client-1")
        assert limiter.is_allowed("client-2")

    def test_window_expiry(self):
        """Old entries should expire, freeing up capacity."""
        limiter = RateLimiter(max_requests=2, window_seconds=1)
        assert limiter.is_allowed("client-1")
        assert limiter.is_allowed("client-1")
        assert not limiter.is_allowed("client-1")
        time.sleep(1.1)
        assert limiter.is_allowed("client-1")
