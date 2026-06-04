"""Shared retrieval strategy registry used by ARC and non-ARC flows."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_bm25_search import (
    MilvusBM25SearchAdapter,
)
from src.reinvention_ai_enterprise_memory.services.hyde_retrieval import (
    retrieve_with_hyde,
)


@dataclass(frozen=True)
class RetrievalExecutionContext:
    """All inputs required to execute one retrieval strategy call."""

    collection_name: str
    query: str
    query_embedding: list[float]
    tenant_id: str
    top_k: int
    similarity_threshold: float
    embedding_service: LiteLLMEmbeddingService | None = None
    llm_model_name: str | None = None
    ingestion_ids: list[str] | str | None = None
    specified_version: int | None = None


class RetrievalStrategy(ABC):
    """Interface for retrieval strategies backed by tenant_config.retrieval_method."""

    @abstractmethod
    def retrieve(self, context: RetrievalExecutionContext) -> tuple[list[dict[str, Any]], str]:
        """Return raw rows and score_key used to build ChunkResult."""


class HybridRetrievalStrategy(RetrievalStrategy):
    """Hybrid retrieval strategy: dense vector + BM25 sparse fusion."""

    def retrieve(self, context: RetrievalExecutionContext) -> tuple[list[dict[str, Any]], str]:
        bm25_adapter = MilvusBM25SearchAdapter()
        rows = bm25_adapter.hybrid_search(
            collection_name=context.collection_name,
            query=context.query,
            query_embedding=context.query_embedding,
            top_k=context.top_k,
            threshold=context.similarity_threshold,
            ingestion_ids=context.ingestion_ids,
            specified_version=context.specified_version,
        )
        return rows, "score"


class SemanticRetrievalStrategy(RetrievalStrategy):
    """Dense vector retrieval strategy."""

    def retrieve(self, context: RetrievalExecutionContext) -> tuple[list[dict[str, Any]], str]:
        milvus = get_milvus_adapter()
        semantic_candidates = milvus.search_similar_semantic(
            collection_name=context.collection_name,
            query_embedding=context.query_embedding,
            tenant_id=context.tenant_id,
            top_k=context.top_k,
            specified_version=context.specified_version,
            ingestion_ids=context.ingestion_ids,
        )
        rows = [
            row
            for row in semantic_candidates
            if float(row.get("score", 0.0) or 0.0) >= context.similarity_threshold
        ]
        return rows, "score"


class HyDERetrievalStrategy(RetrievalStrategy):
    """HyDE retrieval strategy delegated to dedicated HyDE module."""

    def retrieve(self, context: RetrievalExecutionContext) -> tuple[list[dict[str, Any]], str]:
        return retrieve_with_hyde(
            collection_name=context.collection_name,
            query=context.query,
            query_embedding=context.query_embedding,
            tenant_id=context.tenant_id,
            top_k=context.top_k,
            similarity_threshold=context.similarity_threshold,
            embedding_service=context.embedding_service,
            llm_model_name=context.llm_model_name,
            ingestion_ids=context.ingestion_ids,
            specified_version=context.specified_version,
        )


_RETRIEVAL_STRATEGIES: dict[str, RetrievalStrategy] = {
    "hybrid": HybridRetrievalStrategy(),
    "semantic": SemanticRetrievalStrategy(),
    "hyde": HyDERetrievalStrategy(),
}


def get_supported_retrieval_methods() -> set[str]:
    """Return currently registered retrieval strategy names."""
    return set(_RETRIEVAL_STRATEGIES.keys())


def execute_retrieval_method(
    retrieval_method: str,
    context: RetrievalExecutionContext,
) -> tuple[list[dict[str, Any]], str]:
    """Execute retrieval using the registered strategy for retrieval_method."""
    method_key = retrieval_method.lower().strip()
    strategy = _RETRIEVAL_STRATEGIES.get(method_key)
    if strategy is None:
        supported = ", ".join(sorted(get_supported_retrieval_methods()))
        raise ValueError(
            f"Invalid retrieval_method '{retrieval_method}'. Supported methods: {supported}"
        )
    return strategy.retrieve(context)
