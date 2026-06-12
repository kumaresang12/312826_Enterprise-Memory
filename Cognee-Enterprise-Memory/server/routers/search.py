"""Semantic search endpoint over a collection dataset."""
from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..backends import BackendError
from .. import store
from ..upstream import get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["search"])

SUPPORTED_QUERY_TYPES = (
    "SUMMARIES",
    "CHUNKS",
    "RAG_COMPLETION",
    "TRIPLET_COMPLETION",
    "GRAPH_COMPLETION",
    "GRAPH_COMPLETION_DECOMPOSITION",
    "GRAPH_SUMMARY_COMPLETION",
    "CYPHER",
    "NATURAL_LANGUAGE",
    "GRAPH_COMPLETION_COT",
    "GRAPH_COMPLETION_CONTEXT_EXTENSION",
    "TEMPORAL",
    "CODING_RULES",
    "CHUNKS_LEXICAL",
    "AGENTIC_COMPLETION",
)


LEGACY_COMPLETION_TYPES = {
    "GRAPH_COMPLETION",
    "RAG_COMPLETION",
    "TRIPLET_COMPLETION",
    "GRAPH_COMPLETION_DECOMPOSITION",
    "GRAPH_SUMMARY_COMPLETION",
    "GRAPH_COMPLETION_COT",
    "GRAPH_COMPLETION_CONTEXT_EXTENSION",
    "AGENTIC_COMPLETION",
}


class SearchRequest(BaseModel):
    """Body for POST /api/v1/search."""

    model_config = ConfigDict(populate_by_name=True)

    dataset: str | None = Field(
        default=None,
        alias="dataset_name",
        min_length=1,
        description=(
            "Optional dataset name to search. If omitted, the API uses "
            "the most recently updated collection dataset."
        ),
    )
    query: str = Field(
        ...,
        min_length=1,
        description="Natural-language search query.",
    )
    query_type: str = Field(
        default="GRAPH_COMPLETION",
        description=(
            "Upstream search mode. Supported values: "
            + ", ".join(SUPPORTED_QUERY_TYPES)
        ),
    )
    top_k: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum number of chunks to return.",
    )
    filters: dict[str, Any] | None = Field(
        default=None,
        description="Optional backend filter expression forwarded to upstream.",
    )

    @field_validator("query_type", mode="before")
    @classmethod
    def _normalise_query_type(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value


class SearchResult(BaseModel):
    text: str = ""
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchMetadata(BaseModel):
    dataset: str
    top_k: int
    latency_ms: int
    result_count: int


class SearchResponse(BaseModel):
    dataset: str
    query: str
    query_type: str
    results: list[SearchResult] = Field(default_factory=list)
    metadata: SearchMetadata
    # Backward compatibility with existing UI/clients.
    chunks: list[SearchResult] = Field(default_factory=list)


def _chunk_text(row: dict[str, Any]) -> str:
    for key in (
        "text",
        "chunk",
        "content",
        "summary",
        "search_result",
        "answer",
        "response",
        "completion",
        "llm_response",
        "generated_answer",
        "snippet",
    ):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, dict):
            for nested_key in ("text", "answer", "response", "completion", "content"):
                nested = value.get(nested_key)
                if isinstance(nested, str) and nested.strip():
                    return nested
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    return item
                if isinstance(item, dict):
                    for nested_key in ("text", "answer", "response", "completion", "content"):
                        nested = item.get(nested_key)
                        if isinstance(nested, str) and nested.strip():
                            return nested

    # Some upstream responses put the composed answer inside metadata.
    meta = row.get("metadata")
    if isinstance(meta, dict):
        for key in (
            "search_result",
            "answer",
            "response",
            "completion",
            "llm_response",
            "generated_answer",
        ):
            value = meta.get(key)
            if isinstance(value, str) and value.strip():
                return value

        # Nested payloads (metadata.result.answer, etc.).
        for key in ("result", "output", "data"):
            nested = meta.get(key)
            if isinstance(nested, dict):
                for nested_key in ("answer", "response", "completion", "text"):
                    value = nested.get(nested_key)
                    if isinstance(value, str) and value.strip():
                        return value
    return ""


def _chunk_score(row: dict[str, Any]) -> float:
    for key in ("score", "similarity", "distance"):
        value = row.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                pass
    return float("nan")


def _chunk_metadata(row: dict[str, Any]) -> dict[str, Any]:
    meta = row.get("metadata")
    if isinstance(meta, dict):
        return meta
    # Keep helpful context when upstream does not nest metadata.
    slim = {k: v for k, v in row.items() if k not in {"text", "chunk", "content", "summary", "answer", "response", "completion", "snippet", "score", "similarity", "distance"}}
    return slim if isinstance(slim, dict) else {}


async def _resolve_dataset_name(dataset_name: str | None) -> str:
    if isinstance(dataset_name, str) and dataset_name.strip():
        return dataset_name.strip()

    collections = await store.list_all()
    if not collections:
        raise HTTPException(
            status_code=400,
            detail="no collections found; create a collection or pass dataset_name",
        )

    # Pick the most recently updated/created collection when the client omits
    # dataset_name so UI callers can post only query/query_type/top_k.
    ranked = sorted(
        collections,
        key=lambda r: (r.get("updated_at") or r.get("created_at") or ""),
        reverse=True,
    )
    name = str(ranked[0].get("name") or "").strip()
    if not name:
        raise HTTPException(
            status_code=400,
            detail="could not resolve default dataset; pass dataset_name explicitly",
        )
    return name


def _validate_query_type(query_type: str) -> None:
    if query_type in SUPPORTED_QUERY_TYPES:
        return
    valid = ", ".join(SUPPORTED_QUERY_TYPES)
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported query_type '{query_type}'. Valid values: {valid}",
    )


@router.post("/search", response_model=SearchResponse)
async def search(payload: SearchRequest) -> SearchResponse:
    t0 = time.perf_counter()
    dataset_name = await _resolve_dataset_name(payload.dataset)
    _validate_query_type(payload.query_type)
    logger.info(
        "[SEARCH] dataset=%s query=%r query_type=%s top_k=%d filters=%s",
        dataset_name,
        payload.query[:120],
        payload.query_type,
        payload.top_k,
        bool(payload.filters),
    )
    try:
        rows = await get_upstream().search(
            dataset_name,
            payload.query,
            query_type=payload.query_type,
            top_k=payload.top_k,
            filters=payload.filters,
        )
    except BackendError as exc:
        logger.exception("[SEARCH] backend failed for dataset=%s", dataset_name)
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[SEARCH] unexpected failure for dataset=%s", dataset_name)
        raise HTTPException(status_code=502, detail=f"search failed: {exc}") from exc

    results: list[SearchResult] = []
    for r in rows:
        score = _chunk_score(r)
        results.append(
            SearchResult(
                text=_chunk_text(r),
                score=(None if score != score else score),
                metadata=_chunk_metadata(r),
            )
        )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    # Completion query-types generally return synthesized text where ranking
    # scores are often unavailable; keep score=None in such cases.
    if payload.query_type in LEGACY_COMPLETION_TYPES:
        results = [
            SearchResult(text=r.text, score=r.score, metadata=r.metadata)
            for r in results
        ]

    response = SearchResponse(
        dataset=dataset_name,
        query=payload.query,
        query_type=payload.query_type,
        results=results,
        metadata=SearchMetadata(
            dataset=dataset_name,
            top_k=payload.top_k,
            latency_ms=latency_ms,
            result_count=len(results),
        ),
        chunks=results,
    )
    return response
