"""Middleware slots — auth, throttle, request-id logging.

Every middleware here is **off by default** and toggled via env vars
on :mod:`app.config`. Wired in main.py in this order:

    request_id  →  access_log  →  auth  →  throttle  →  router
"""

from app.middleware.auth import BearerAuthMiddleware
from app.middleware.logging import AccessLogMiddleware, RequestIdMiddleware
from app.middleware.throttle import ThrottleMiddleware

__all__ = [
    "AccessLogMiddleware",
    "BearerAuthMiddleware",
    "RequestIdMiddleware",
    "ThrottleMiddleware",
]
