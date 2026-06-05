"""POST /api/v1/migrate — relational DB → cognee graph."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.models.requests import MigrateRequest
from app.models.responses import MigrateResponse
from app.services.migration_runner import run_migration

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["migrate"])


@router.post("/migrate", response_model=MigrateResponse)
async def migrate(req: MigrateRequest) -> MigrateResponse:
    """Run a synchronous relational-DB migration into a cognee dataset.

    Status mapping:
      * 400 — bad / incomplete connection params (caught up front so
              we don't poison cognee's lru-cached engine factory).
      * 502 — anything that escapes the SDK call (auth, network,
              schema fetch, cognify failure). The proxy convention
              throughout the IH stack is "I delegated and it broke" =
              502.
      * 200 — migration completed; counts + table list in the body.
    """
    logger.info(
        "[MIGRATE] dataset=%s provider=%s db=%s schema_only=%s",
        req.dataset_name,
        req.db_provider,
        req.db_name,
        req.schema_only,
    )

    try:
        return await run_migration(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[MIGRATE] failed for dataset=%s", req.dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"cognee.migrate failed: {exc}",
        ) from exc
