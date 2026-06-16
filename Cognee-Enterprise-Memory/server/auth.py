"""Bearer-token auth middleware for Enterprise Memory API."""

from __future__ import annotations

import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .config import settings

logger = logging.getLogger(__name__)

_UNAUTHENTICATED_PATHS = {
    "/",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
}


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Reject missing/invalid Bearer tokens when EM auth is enabled."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if (not settings.auth_enabled) or path in _UNAUTHENTICATED_PATHS or path.startswith("/static"):
            return await call_next(request)

        if not settings.auth_token:
            logger.error(
                "[AUTH] EM_AUTH_ENABLED=true but EM_AUTH_TOKEN is empty; rejecting requests"
            )
            return JSONResponse(
                status_code=503,
                content={"detail": "Enterprise Memory auth is misconfigured."},
            )

        auth = request.headers.get("authorization", "")
        LoggerAdapter(logger, {"path": path}).info("Auth check for request", auth=auth)
        if not auth.startswith("Bearer "):
            return JSONResponse(status_code=401, content={"detail": "Missing Bearer token."})
        token = auth.removeprefix("Bearer ").strip()
        if token != settings.auth_token:
            return JSONResponse(status_code=403, content={"detail": "Invalid token."})
        return await call_next(request)
