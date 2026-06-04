"""HyDE-specific retrieval helpers isolated from generic retrieval strategy wiring."""

from __future__ import annotations

import logging
from typing import Any

from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

logger = logging.getLogger(__name__)

_HYDE_SYSTEM = (
    "Write a short, confident, plausible-sounding answer to the user's question. "
    "It must be 3-5 sentences, declarative, and read like an excerpt from a knowledge base. "
    "Do not say 'I don't know' or hedge - even if uncertain, give the most likely-correct answer. "
    "Do NOT mention you are guessing."
)


def _generate_hypothesis(
    query: str,
    embedding_service: LiteLLMEmbeddingService | None,
    llm_model_name: str | None,
) -> str:
    """Generate a hypothetical answer passage used as the embedding anchor."""
    if embedding_service is None or not llm_model_name:
        return query

    prompt = f"{_HYDE_SYSTEM}\n\nUser question: {query}"
    try:
        hypothesis = embedding_service.generate_llm_response(
            prompt=prompt,
            model=llm_model_name,
            temperature=0.3,
            max_tokens=200,
        )
        if hypothesis and hypothesis.strip():
            return hypothesis.strip()
    except Exception:
        logger.exception("HyDE hypothesis generation failed; falling back to original query")

    return query


def retrieve_with_hyde(
    *,
    collection_name: str,
    query: str,
    query_embedding: list[float],
    tenant_id: str,
    top_k: int,
    similarity_threshold: float,
    embedding_service: LiteLLMEmbeddingService | None = None,
    llm_model_name: str | None = None,
    ingestion_ids: list[str] | str | None = None,
    specified_version: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Execute HyDE retrieval.
    
    HyDE flow:
    1. Ask LLM for a hypothetical answer passage.
    2. Embed that passage.
    3. Run semantic search with that embedding.
    
    Args:
        collection_name: Milvus collection name
        query: Original user query
        query_embedding: Original query embedding (fallback)
        tenant_id: Tenant identifier
        top_k: Number of results to return
        similarity_threshold: Minimum similarity threshold
        embedding_service: Service for generating embeddings
        llm_model_name: LLM model name for hypothesis generation
        ingestion_ids: Optional ingestion ID filter
        specified_version: Optional version filter
        
    Returns:
        Tuple of (results list, score_key string)
    """

    hypothesis = _generate_hypothesis(
        query=query,
        embedding_service=embedding_service,
        llm_model_name=llm_model_name,
    )

    hyde_query_embedding = query_embedding
    if embedding_service is not None:
        try:
            hyde_query_embedding = embedding_service.generate_embedding(hypothesis)
        except Exception:
            logger.exception("HyDE embedding generation failed; using original query embedding")

    logger.info(
        "HyDE retrieval executing with hypothesis length=%s",
        len(hypothesis),
    )

    milvus = get_milvus_adapter()
    semantic_candidates = milvus.search_similar_semantic(
        collection_name=collection_name,
        query_embedding=hyde_query_embedding,
        tenant_id=tenant_id,
        top_k=top_k,
        specified_version=specified_version,
        ingestion_ids=ingestion_ids,
    )

    rows = [
        row
        for row in semantic_candidates
        if float(row.get("score", 0.0) or 0.0) >= similarity_threshold
    ]
    return rows, "score"
