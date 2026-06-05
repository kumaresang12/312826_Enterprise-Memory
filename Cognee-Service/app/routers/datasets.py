"""Dataset endpoints (add + cognify + list).

These deliberately match Cognee's public API path conventions so the
IH-side HTTP client never has to special-case our wrapper vs. an
upstream Cognee deployment.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import settings
from app.dependencies import get_cognee_client
from app.models.requests import CognifyRequest
from app.models.responses import AddResponse, CognifyResponse
from app.services.cognee_client import CogneeClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["datasets"])


@router.get("/datasets", response_model=list[dict[str, Any]])
async def list_datasets(
    client: CogneeClient = Depends(get_cognee_client),
) -> list[dict[str, Any]]:
    """List datasets known to the upstream Cognee server.

    Diagnostic / safety endpoint. Lets clients (IH, test-chat, the
    canvas, ops scripts) verify exactly which datasets exist before
    staging a search. Especially useful when the same Cognee server has
    been used by multiple uploads over time — confirming the staging
    surface is clean rules out the most common "wrong document
    answered" failure mode (two unrelated docs sharing one dataset).

    Response shape mirrors upstream Cognee: a list of objects with at
    minimum ``id`` and ``name`` per dataset.
    """
    try:
        return await client.list_datasets()
    except Exception as exc:  # noqa: BLE001
        logger.exception("[DATASETS/list] failed")
        raise HTTPException(
            status_code=502, detail=f"cognee.datasets failed: {exc}"
        ) from exc


@router.post("/add", response_model=AddResponse, status_code=201)
async def add(
    datasetName: str,
    data: list[UploadFile] = File(
        ..., description="One or more files to ingest into Cognee."
    ),
    client: CogneeClient = Depends(get_cognee_client),
) -> AddResponse:
    """Upload one or more files into a Cognee dataset.

    The dataset name is opaque to Cognee-Service — IH reuses the same
    string as ``ProjectDocument.ingestion_id`` so canvas / IH never has
    to translate between the two.
    """
    if not data:
        raise HTTPException(status_code=400, detail="At least one file is required.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    payloads: list[tuple[str, bytes]] = []
    total = 0
    for upload in data:
        content = await upload.read()
        total += len(content)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Upload exceeds max_upload_mb={settings.max_upload_mb}MB. "
                    "Increase COGNEE_MAX_UPLOAD_MB or split the request."
                ),
            )
        payloads.append((upload.filename or "unnamed", content))

    logger.info(
        "[ADD] dataset=%s files=%d total_bytes=%d", datasetName, len(payloads), total
    )

    try:
        result = await client.add_files(datasetName, payloads)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[ADD] failed for dataset=%s", datasetName)
        raise HTTPException(status_code=502, detail=f"cognee.add failed: {exc}") from exc

    return AddResponse(
        dataset=datasetName,
        files_ingested=result.get("files_ingested", len(payloads)),
        detail=result,
    )


@router.post("/cognify", response_model=CognifyResponse)
async def cognify(
    payload: CognifyRequest,
    client: CogneeClient = Depends(get_cognee_client),
) -> CognifyResponse:
    """Run Cognee's graph build / refresh on a dataset.

    Idempotent — re-running on an already-cognified dataset is how
    incremental file additions are picked up.
    """
    logger.info("[COGNIFY] dataset=%s", payload.dataset_name)
    try:
        result = await client.cognify(payload.dataset_name)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[COGNIFY] failed for dataset=%s", payload.dataset_name)
        raise HTTPException(
            status_code=502, detail=f"cognee.cognify failed: {exc}"
        ) from exc
    return CognifyResponse(
        dataset=payload.dataset_name,
        status=result.get("status", "ok"),
        detail=result.get("detail"),
    )
