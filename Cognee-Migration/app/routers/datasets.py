"""GET /api/v1/datasets — list datasets owned by the service account."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.models.responses import DatasetDTO
from app.services.graph_introspect import list_datasets_for_service_account

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["datasets"])


@router.get("/datasets", response_model=list[DatasetDTO])
async def list_datasets() -> list[DatasetDTO]:
    """Return datasets visible to the service account.

    The test page reads from here to populate its dropdown after a
    migrate succeeds. Stays consistent with what Cognee-Service's
    /api/v1/datasets surfaces (same identity, same scope) — so a
    dataset created here is immediately visible through both.
    """
    try:
        return await list_datasets_for_service_account()
    except Exception as exc:  # noqa: BLE001
        logger.exception("[DATASETS] failed")
        raise HTTPException(
            status_code=502,
            detail=f"cognee.list_datasets failed: {exc}",
        ) from exc
