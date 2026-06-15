"""Search endpoint."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import get_cognee_client
from app.models.requests import SearchRequest
from app.models.responses import SearchChunk, SearchResponse
from app.services.cognee_client import CogneeClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def search(
    payload: SearchRequest,
    client: CogneeClient = Depends(get_cognee_client),
) -> SearchResponse:
    """Search a cognified dataset for chunks relevant to ``query``."""
    logger.info(
        "[SEARCH] dataset=%s query=%r query_type=%s top_k=%d",
        payload.dataset_name,
        payload.query[:120],
        payload.query_type,
        payload.top_k,
    )
    try:
        chunks = await client.search(
            dataset=payload.dataset_name,
            query=payload.query,
            query_type=payload.query_type,
            top_k=payload.top_k,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("[SEARCH] failed for dataset=%s", payload.dataset_name)
        raise HTTPException(status_code=502, detail=f"cognee.search failed: {exc}") from exc

    return SearchResponse(
        dataset=payload.dataset_name,
        query=payload.query,
        chunks=[
            SearchChunk(text=c.text, score=c.score, metadata=c.metadata)
            for c in chunks
        ],
    )
