"""In-process token-bucket throttling (per client IP).

POC-grade only. The middleware contract is structured so the bucket
store can later be replaced with Redis (or a shared cache) without
touching call sites — only the ``_get_bucket`` lookup changes.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class ThrottleMiddleware(BaseHTTPMiddleware):
    """Reject calls that exceed ``throttle_rps`` per IP when enabled."""

    def __init__(self, app):  # noqa: D401
        super().__init__(app)
        self._buckets: dict[str, _Bucket] = {}

    def _get_bucket(self, key: str, now: float) -> _Bucket:
        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = _Bucket(tokens=float(settings.throttle_burst), last_refill=now)
            self._buckets[key] = bucket
        return bucket

    async def dispatch(self, request: Request, call_next):
        if not settings.throttle_enabled:
            return await call_next(request)

        client_host = request.client.host if request.client else "anon"
        now = time.monotonic()
        bucket = self._get_bucket(client_host, now)

        elapsed = now - bucket.last_refill
        bucket.tokens = min(
            float(settings.throttle_burst),
            bucket.tokens + elapsed * settings.throttle_rps,
        )
        bucket.last_refill = now

        if bucket.tokens < 1.0:
            logger.warning(
                "[THROTTLE] reject %s — tokens=%.2f, rps=%d",
                client_host,
                bucket.tokens,
                settings.throttle_rps,
            )
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers={"Retry-After": "1"},
            )

        bucket.tokens -= 1.0
        return await call_next(request)
