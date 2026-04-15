"""
Semantic search queries for Mem0 implementation.

Each query includes timing measurement and returns results with latency.
"""

import time
from typing import Dict, Any, List, Tuple
from mem0_impl.memory_service import MemoryService


def search_context(
    service: MemoryService, query: str, top_k: int = 5
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Search for relevant context frames using semantic similarity.

    Uses Mem0's semantic search with Milvus vector store backend.

    Args:
        service: MemoryService instance
        query: Search query string
        top_k: Number of top results to return

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    start = time.perf_counter()
    results = service.search_memory(query, limit=top_k)
    elapsed = (time.perf_counter() - start) * 1000

    # Format results for consistent output
    formatted_results = []
    if results:
        if isinstance(results, list):
            for result in results:
                if isinstance(result, dict):
                    formatted_results.append(
                        {
                            "text": result.get("text", result.get("memory", ""))[:100],
                            "score": result.get("score", result.get("similarity", 0)),
                        }
                    )
                else:
                    formatted_results.append({"text": str(result)[:100], "score": 0})

    return formatted_results, elapsed
