"""
ARC Pipeline — Step 1: Query Optimization

Rewrites the user's raw/conversational query into a cleaner search query
that performs better against Milvus vector/BM25 search.
"""

import logging

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.services.arc.prompts import OPTIMIZER_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


def optimize_query(
    query: str,
    llm_service: LiteLLMEmbeddingService,
    llm_model: str,
) -> list[str]:
    """Rewrite the user query into optimised sub-queries for embedding search.

    Args:
        query: Original user query.
        llm_service: LiteLLM service for LLM calls.
        llm_model: Model name from tenant config.

    Returns:
        List of sub-queries (max 3). Falls back to [original query] on failure.
    """
    try:
        prompt = f"{OPTIMIZER_SYSTEM_PROMPT}\n\nUser query: {query}"
        response = llm_service.generate_llm_response(
            prompt=prompt,
            model=llm_model,
            temperature=0.0,
            max_tokens=300,
        )

        if not response or not response.strip():
            logger.warning("Empty response from query optimizer, using original query")
            return [query]

        # Parse response: split by newline, take non-empty lines, cap at 3
        queries = [line.strip() for line in response.strip().split("\n") if line.strip()]
        if not queries:
            logger.warning("No valid queries parsed from optimizer response, using original")
            return [query]

        return queries[:3]

    except Exception:
        logger.exception("Query optimization failed, using original query")
        return [query]
