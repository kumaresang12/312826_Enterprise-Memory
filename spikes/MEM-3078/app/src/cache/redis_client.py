import hashlib
import json

from redis.asyncio import Redis

from src.config import settings


class RedisCache:
    def __init__(self) -> None:
        self.client = Redis.from_url(settings.redis_url, decode_responses=True)

    async def get_json(self, key: str) -> dict | None:
        val = await self.client.get(key)
        if not val:
            return None
        return json.loads(val)

    async def set_json(self, key: str, value: dict, ttl: int | None = None) -> None:
        await self.client.set(key, json.dumps(value), ex=ttl or settings.redis_ttl_seconds)

    async def close(self) -> None:
        await self.client.aclose()


def cache_key(prefix: str, tenant_id: str, project_id: str, user_query: str) -> str:
    normalized_query = " ".join(user_query.split())
    query_hash = hashlib.sha256(normalized_query.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:{tenant_id}:{project_id}:q:{query_hash}"
