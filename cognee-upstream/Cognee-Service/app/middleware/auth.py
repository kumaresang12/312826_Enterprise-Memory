"""Bearer-token auth middleware (off by default).

POC: static-token check. Production swap-in points clearly marked.
"""

from __future__ import annotations

import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)

# Endpoints that bypass auth even when it is enabled.
_UNAUTHENTICATED_PATHS = {"/health", "/docs", "/openapi.json", "/redoc"}


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Reject requests missing/with-wrong Bearer token when enabled.

    When ``COGNEE_AUTH_ENABLED=false`` (default) this middleware is a
    no-op. When enabled and ``COGNEE_AUTH_TOKEN`` is unset, the service
    fails-closed (all requests rejected) so a misconfigured deployment
    never accidentally exposes Cognee.
    """

    async def dispatch(self, request: Request, call_next):
        if not settings.auth_enabled or request.url.path in _UNAUTHENTICATED_PATHS:
            return await call_next(request)

        if not settings.auth_token:
            logger.error(
                "[AUTH] auth_enabled=true but COGNEE_AUTH_TOKEN is empty — "
                "rejecting all requests (fail-closed)."
            )
            return JSONResponse(
                status_code=503,
                content={"detail": "Cognee-Service auth is misconfigured."},
            )

        header = request.headers.get("authorization", "")
        # TODO: replace with JWT / Keycloak introspection in production.
        if not header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing Bearer token."},
            )
        if header.removeprefix("Bearer ").strip() != settings.auth_token:
            return JSONResponse(
                status_code=403,
                content={"detail": "Invalid token."},
            )
        return await call_next(request)
