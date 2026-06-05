"""Process-wide singletons + concurrency primitives for Cognee-Migration.

Two pieces of state live here:

* **MIGRATION_LOCK** — an :class:`asyncio.Lock` that serialises any
  operation which mutates cognee's *global* configuration objects.
  ``get_migration_config()`` and the per-dataset graph/vector
  ``ContextVar`` setters in cognee are not safe to interleave across
  two concurrent calls in the same process. We never need throughput
  on the migration path (these are batch jobs); we DO need
  correctness. A single lock is the simplest safe gate.

* **service_account_user** — lazily-resolved cognee ``User`` row for
  the service-account email. Resolving requires a relational-DB
  query, so caching it across calls saves a round-trip per request
  and matches how Cognee-Service treats its JWT.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


# ── Global gate for SDK calls that touch shared cognee state ────────
# Reach for this whenever you call ``get_migration_config()``,
# ``set_database_global_context_variables()``, or ``get_graph_engine()``
# in a write-y way. The granularity is "one cognee SDK operation at a
# time per process" — fine for a single-tenant POC service; the next
# step up would be per-dataset locking when multi-tenant support is
# needed.
MIGRATION_LOCK = asyncio.Lock()


# Cached cognee.modules.users.models.User — typed as Any so we don't
# force ``import cognee`` at module load. Resolution happens lazily
# via :func:`get_service_account_user`.
_service_user: Any | None = None
_user_lock = asyncio.Lock()


async def get_service_account_user() -> Any:
    """Return the cognee User row for the configured service account.

    Resolution is lazy + cached for process lifetime:
      1. Try ``get_user_by_email(settings.service_email)``.
      2. On miss, ``create_user(email, password)`` then retry the
         lookup so we get the full ORM row (with roles + tenants
         eager-loaded).
      3. Cache the result. Subsequent calls return it immediately.

    A double-checked lock keeps the create path race-free if two
    requests hit a cold service simultaneously.
    """
    global _service_user
    if _service_user is not None:
        return _service_user

    async with _user_lock:
        if _service_user is not None:
            return _service_user

        # Imported lazily so a misconfigured cognee env doesn't crash
        # the FastAPI process at import time — instead we surface a
        # clean error when the first migrate request lands.
        try:
            from cognee.modules.users.methods import (
                create_user,
                get_user_by_email,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Could not import the cognee SDK — Cognee-Migration is "
                "running in a venv that doesn't have it installed. "
                "Activate the cognee venv (typically "
                "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1) "
                "and restart `python -m app.main`. Underlying error: "
                f"{exc}"
            ) from exc

        user = await get_user_by_email(settings.service_email)
        if user is None:
            logger.info(
                "[BOOT] Service-account user %s not found — creating",
                settings.service_email,
            )
            try:
                await create_user(
                    email=settings.service_email,
                    password=settings.service_password,
                    is_verified=True,
                )
            except Exception as exc:  # noqa: BLE001
                # Most common cause: user was created in parallel by
                # Cognee-Service's JWT path. Re-query and continue.
                logger.info(
                    "[BOOT] create_user raised (%s); re-querying — "
                    "likely a race with Cognee-Service's first login.",
                    exc.__class__.__name__,
                )
            user = await get_user_by_email(settings.service_email)
            if user is None:
                raise RuntimeError(
                    f"Could not resolve or create service-account user "
                    f"{settings.service_email!r}. Verify Cognee can reach "
                    f"its relational store and the password meets "
                    f"fastapi-users' validation rules."
                )
            logger.info(
                "[BOOT] Service-account user ready: id=%s email=%s",
                user.id,
                user.email,
            )
        else:
            logger.info(
                "[BOOT] Reusing existing service-account user: id=%s email=%s",
                user.id,
                user.email,
            )

        _service_user = user
        return _service_user
