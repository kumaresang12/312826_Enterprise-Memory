"""Process-wide singletons + concurrency primitives for Cognee-CodeGraph.

Two pieces of state live here:

* **CODEGRAPH_LOCK** — an :class:`asyncio.Lock` that serialises any
  operation which mutates cognee's *global* configuration objects
  (``set_database_global_context_variables``, ``get_graph_engine``
  factory, …). Same single-lock pattern Cognee-Migration uses; fine
  for a single-tenant POC service.
* **JOBS** — in-process registry of running / completed ingest jobs.
  Background ingestion is long-running (minutes for a medium repo)
  so the HTTP layer returns ``job_id`` immediately and the client
  polls ``GET /api/v1/code/jobs/{id}``. Lives in memory only —
  restarts drop history, which is acceptable for a POC.
* **service_account_user** — lazily-resolved cognee ``User`` row for
  the service-account email. Resolving requires a relational-DB
  query, so caching it across calls saves a round-trip per request.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


# Global gate for SDK calls. Reach for it whenever you touch
# ``set_database_global_context_variables``, ``get_graph_engine``,
# ``add_data_points``, or anything else that mutates cognee's
# global config / ContextVars.
CODEGRAPH_LOCK = asyncio.Lock()


# ── Background job registry ────────────────────────────────────────


@dataclass
class JobState:
    """State of a single ingest job, exposed via ``/jobs/{id}``."""

    job_id: str
    dataset_name: str
    status: str = "queued"  # queued / running / success / failed
    message: str = ""
    files_seen: int = 0
    files_parsed: int = 0
    functions: int = 0
    classes: int = 0
    edges_calls: int = 0
    edges_imports: int = 0
    edges_inherits: int = 0
    tests: int = 0
    routes: int = 0
    config_keys: int = 0
    edges_reads_config: int = 0
    cognify_status: str = "skipped"  # skipped / running / success / partial / failed
    cognify_message: str = ""
    started_at: float | None = None
    finished_at: float | None = None
    error: str | None = None
    languages: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "dataset_name": self.dataset_name,
            "status": self.status,
            "message": self.message,
            "files_seen": self.files_seen,
            "files_parsed": self.files_parsed,
            "functions": self.functions,
            "classes": self.classes,
            "tests": self.tests,
            "routes": self.routes,
            "config_keys": self.config_keys,
            "edges": {
                "calls": self.edges_calls,
                "imports": self.edges_imports,
                "inherits": self.edges_inherits,
                "reads_config": self.edges_reads_config,
            },
            "cognify": {
                "status": self.cognify_status,
                "message": self.cognify_message,
            },
            "languages": self.languages,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "skipped": self.skipped[:20],  # cap so the JSON stays sane
        }


# Job registry keyed on ``job_id``. Use the lock when mutating from
# multiple coroutines.
JOBS: dict[str, JobState] = {}
JOBS_LOCK = asyncio.Lock()


# ── Service account ────────────────────────────────────────────────


_service_user: Any | None = None
_user_lock = asyncio.Lock()


async def get_service_account_user() -> Any:
    """Return the cognee User row for the configured service account.

    Resolution is lazy + cached for process lifetime. Pattern is
    identical to Cognee-Migration so an ingest done here is owned by
    the same identity that Cognee-Service authenticates as — meaning
    a dataset created here is immediately searchable through the
    regular proxy without any cross-account permission detour.
    """
    global _service_user
    if _service_user is not None:
        return _service_user

    async with _user_lock:
        if _service_user is not None:
            return _service_user

        try:
            from cognee.modules.users.methods import (
                create_user,
                get_user_by_email,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Could not import the cognee SDK — Cognee-CodeGraph is "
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
