"""Response models for the Cognee Service."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AddResponse(BaseModel):
    """Response from POST /api/v1/add."""

    dataset: str
    files_ingested: int
    detail: dict[str, Any] | None = None


class CognifyResponse(BaseModel):
    """Response from POST /api/v1/cognify."""

    dataset: str
    status: str = Field(
        default="ok",
        description="High-level outcome — 'ok' or 'error'.",
    )
    detail: dict[str, Any] | None = None


class SearchChunk(BaseModel):
    """One chunk returned from a Cognee search."""

    text: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    """Response from POST /api/v1/search."""

    dataset: str
    query: str
    chunks: list[SearchChunk] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Response from GET /health."""

    status: str = "healthy"
    service: str = "cognee-service"
    version: str = "0.1.0"
