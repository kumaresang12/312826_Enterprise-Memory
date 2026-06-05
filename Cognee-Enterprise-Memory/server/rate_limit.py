"""App-level rate limiting + concurrency cap.

Two protections, both in-memory (single-worker scoped):

1. **Per-IP sliding window** — max ``rate_limit_per_minute`` requests in
   any rolling 60s window per client IP.
2. **Global concurrency cap** — at most ``rate_limit_max_concurrent``
   requests in flight across the whole process at any moment.

On breach we return a generic JSON 429 (no internal detail leaked):

    {"detail": "Service busy. Please wait a moment and try again."}

Health checks, the UI, static assets and the trace endpoints bypass
the limiter so operators can always inspect the service.

NOTE: in-memory state means a multi-worker deployment will multiply
the effective budget by the worker count. For a shared budget, swap
``_HitLog`` for Redis / the existing Postgres pool.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings

logger = logging.getLogger(__name__)

_BYPASS_PREFIXES = (
    "/static", "/health", "/docs", "/openapi.json", "/redoc",
    "/api/v1/_traces",
)

_WINDOW_SECONDS = 60.0
_GENERIC_BODY = {"detail": "Service busy. Please wait a moment and try again."}


def _client_key(request: Request) -> str:
    # Honor a trusted reverse-proxy header if present, else peer IP.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window per-IP + global semaphore."""

    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._sem = asyncio.Semaphore(max(1, settings.rate_limit_max_concurrent))
        self._per_min = max(1, settings.rate_limit_per_minute)
        self._retry_after = max(1, settings.rate_limit_retry_after_seconds)

    def _too_many(self) -> JSONResponse:
        return JSONResponse(
            _GENERIC_BODY,
            status_code=429,
            headers={"Retry-After": str(self._retry_after)},
        )

    async def _check_window(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - _WINDOW_SECONDS
        async with self._lock:
            log = self._hits[key]
            while log and log[0] < cutoff:
                log.popleft()
            if len(log) >= self._per_min:
                return False
            log.append(now)
            # Opportunistic GC: drop empty deques for long-idle IPs.
            if len(self._hits) > 4096:
                for k in [k for k, v in self._hits.items() if not v]:
                    self._hits.pop(k, None)
        return True

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == "/" or any(path.startswith(p) for p in _BYPASS_PREFIXES):
            return await call_next(request)

        key = _client_key(request)
        if not await self._check_window(key):
            logger.info("rate limit: per-IP window exceeded ip=%s path=%s", key, path)
            return self._too_many()

        # Non-blocking acquire: refuse fast instead of letting requests pile up.
        try:
            await asyncio.wait_for(self._sem.acquire(), timeout=0.001)
        except asyncio.TimeoutError:
            logger.info("rate limit: global concurrency saturated path=%s", path)
            return self._too_many()
        try:
            return await call_next(request)
        finally:
            self._sem.release()
