"""Request-id + structured access log middleware."""

from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger("cognee.access")


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Stamp every request with an X-Request-Id (echoed in response).

    If the caller supplies the header it is preserved; otherwise a v4
    UUID is generated. Downstream handlers read ``request.state.request_id``.
    """

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["x-request-id"] = rid
        return response


class AccessLogMiddleware(BaseHTTPMiddleware):
    """One-line access log per request (method, path, status, ms, rid)."""

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
            return response
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            rid = getattr(request.state, "request_id", "-")
            status = getattr(locals().get("response", None), "status_code", 500)
            logger.info(
                "%s %s -> %s (%.1fms) rid=%s",
                request.method,
                request.url.path,
                status,
                elapsed_ms,
                rid,
            )
