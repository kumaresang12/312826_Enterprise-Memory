"""Request body models for the Cognee Service."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CognifyRequest(BaseModel):
    """Run Cognee's graph build / refresh on a dataset."""

    dataset_name: str = Field(
        ...,
        description="Cognee dataset name (free-form string).",
    )


class SearchRequest(BaseModel):
    """Search a Cognee dataset for chunks relevant to a query."""

    dataset_name: str = Field(
        ...,
        description="Cognee dataset name (must already be cognified).",
    )
    query: str = Field(
        ...,
        min_length=1,
        description="Natural-language search query.",
    )
    query_type: str = Field(
        default="GRAPH_COMPLETION",
        description="Cognee search mode (e.g. GRAPH_COMPLETION, CHUNKS, SUMMARIES).",
    )
    top_k: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of chunks to return.",
    )
