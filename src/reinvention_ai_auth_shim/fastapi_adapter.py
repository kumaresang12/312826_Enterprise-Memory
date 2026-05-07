import logging
import os
import uuid
from typing import Iterable

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from src.reinvention_ai_enterprise_memory.utils.event_emitters import (
    build_event_context,
    emit_event,
)

from .decision_client import check_decision
from .jwt_validator import validate_token
from .models import TokenClaims, build_token_claims

logger = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)
DEFAULT_EXEMPT_PATHS = {
    "/",
    "/docs",
    "/docs/oauth2-redirect",
    "/openapi.json",
    "/redoc",
}


def _normalize_path(path: str) -> str:
    root_path = (os.getenv("ROOT_PATH", "") or "").rstrip("/")
    if root_path and path.startswith(root_path + "/"):
        return path[len(root_path):] or "/"
    if root_path and path == root_path:
        return "/"
    return path


def _should_skip(path: str, exempt_paths: Iterable[str]) -> bool:
    path = _normalize_path(path)
    if path in exempt_paths:
        return True
    return any(path.startswith(prefix.rstrip("/") + "/") for prefix in exempt_paths if prefix not in {"/"})


def _authenticate_token(token: str) -> TokenClaims:
    payload = validate_token(token)
    token_claims = build_token_claims(payload)
    allowed = check_decision(payload, resource="enterprise-memory", action="access")
    if not allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied by policy")
    return token_claims


def _derive_error_reason(exc: Exception) -> str:
    """Map auth validation exceptions to stable error reason codes."""
    message = str(exc).lower()
    if "expired" in message:
        return "token_expired"
    return "token_invalid"


async def _emit_auth_token_failed_event(
    *,
    request: Request,
    trace_id: str,
    error_reason: str,
) -> None:
    """Emit auth failure event without impacting auth response flow."""
    try:
        await emit_event(
            event_type="memory.auth.token.failed",
            context=build_event_context(
                request,
                trace_id=trace_id,
                status="failure",
            ),
            payload={
                "description": "JWT/OAuth token validation failed",
                "severity": "error",
                "endpoint": request.url.path,
                "error_reason": error_reason,
                "trace_id": trace_id,
            },
            key=trace_id,
        )
    except Exception as emit_exc:  # noqa: BLE001
        logger.warning("Failed to emit memory.auth.token.failed event: %s", emit_exc, exc_info=True)


class AuthShimMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, exempt_paths: Iterable[str] | None = None):
        super().__init__(app)
        self.exempt_paths = set(exempt_paths or DEFAULT_EXEMPT_PATHS)

    async def dispatch(self, request: Request, call_next):
        if request.method.upper() == "OPTIONS":
            return await call_next(request)

        if getattr(request.app.state, "auth_shim_bypass", False):
            return await call_next(request)

        if _should_skip(request.url.path, self.exempt_paths):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        scheme = ""
        token = ""
        if auth_header:
            parts = auth_header.split(None, 1)
            if len(parts) == 2:
                scheme, token = parts[0], parts[1].strip()

        if not auth_header or scheme.lower() != "bearer" or not token:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Missing Bearer token"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        trace_id = (
            request.headers.get("trace-id")
            or request.headers.get("x-trace-id")
            or str(uuid.uuid4())
        )

        try:
            request.state.token_claims = _authenticate_token(token)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        except ValueError as exc:
            await _emit_auth_token_failed_event(
                request=request,
                trace_id=trace_id,
                error_reason=_derive_error_reason(exc),
            )
            logger.exception("Token validation failed in AuthShimMiddleware")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Invalid Bearer token"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        return await call_next(request)


def get_token_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> TokenClaims:
    existing_claims = getattr(request.state, "token_claims", None)
    if isinstance(existing_claims, TokenClaims):
        return existing_claims

    if credentials is None or not credentials.credentials.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return _authenticate_token(credentials.credentials.strip())
    except HTTPException:
        raise
    except ValueError as exc:
        logger.exception("Token validation failed in get_token_claims")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc