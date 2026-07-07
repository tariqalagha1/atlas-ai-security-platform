"""Redis client wrapper for session and token storage."""

from typing import Any

import redis.asyncio as aioredis

from .config import config


class RedisClient:
    """Async Redis client for session and token management."""

    def __init__(self):
        self._redis: aioredis.Redis | None = None

    async def connect(self):
        """Initialize the Redis connection pool."""
        self._redis = aioredis.Redis(
            host=config.REDIS_HOST,
            port=config.REDIS_PORT,
            db=config.REDIS_DB,
            password=config.REDIS_PASSWORD or None,
            decode_responses=True,
        )
        await self._redis.ping()

    async def disconnect(self):
        """Close the Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None

    @property
    def client(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("Redis client not connected. Call connect() first.")
        return self._redis

    async def set(self, key: str, value: str, expire: int | None = None) -> bool:
        """Set a key with optional expiry in seconds."""
        return await self._redis.set(key, value, ex=expire)

    async def get(self, key: str) -> str | None:
        """Get a value by key."""
        return await self._redis.get(key)

    async def delete(self, key: str) -> int:
        """Delete one or more keys."""
        return await self._redis.delete(key)

    async def exists(self, key: str) -> bool:
        """Check if a key exists."""
        return await self._redis.exists(key) > 0

    async def sadd(self, key: str, *values: str) -> int:
        """Add members to a set."""
        return await self._redis.sadd(key, *values)

    async def srem(self, key: str, *values: str) -> int:
        """Remove members from a set."""
        return await self._redis.srem(key, *values)

    async def smembers(self, key: str) -> set[str]:
        """Get all members of a set."""
        return await self._redis.smembers(key)


# Global Redis client instance
redis_client = RedisClient()
