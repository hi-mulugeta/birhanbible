"""
Tiny async cache layer. Memory by default; Redis if configured.
"""

import json
import time
from typing import Any
from app.core.config import settings


class MemoryCache:
    def __init__(self):
        self._store: dict[str, tuple[Any, float]] = {}

    async def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if not entry:
            return None
        value, expires_at = entry
        if expires_at and expires_at < time.time():
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        self._store[key] = (value, time.time() + ttl if ttl else 0)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)


class RedisCache:
    def __init__(self, url: str):
        import redis.asyncio as aioredis

        self._client = aioredis.from_url(url, decode_responses=True)

    async def get(self, key: str) -> Any | None:
        raw = await self._client.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        await self._client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)

    async def delete(self, key: str) -> None:
        await self._client.delete(key)


def _make_cache():
    if settings.CACHE_BACKEND == "redis":
        try:
            return RedisCache(settings.REDIS_URL)
        except Exception:
            return MemoryCache()
    return MemoryCache()


cache = _make_cache()
