"""Read-only trace inspection endpoints (in-memory ring buffer)."""
from __future__ import annotations

from fastapi import APIRouter, Query

from .. import tracing

router = APIRouter(prefix="/api/v1/_traces", tags=["traces"])


@router.get("")
async def list_traces(limit: int = Query(100, ge=1, le=200)) -> dict:
    items = tracing.list_traces(limit=limit)
    return {"count": len(items), "items": items}


@router.delete("")
async def clear_traces() -> dict:
    tracing.clear()
    return {"cleared": True}
