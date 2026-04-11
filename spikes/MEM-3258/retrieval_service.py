"""End-to-end retrieval orchestration: query optimization -> EM retrieval -> selection -> response."""

import argparse
import json
import logging
from typing import Callable

import requests

from config import (
    EM_ACCESS_TOKEN,
    EM_BASE_URL,
    EM_CLASSIFICATION_CONTEXT,
    EM_LANGUAGE,
    EM_TENANT_ID,
)
from query_optimizer import optimize_query
from relevance_detector import is_arc_relevant
from selection_service import Entity, SelectionResult, select_entities

log = logging.getLogger(__name__)

RETRIEVAL_FETCH_K = 30


def _resolve_token(token: str | Callable[[], str]) -> str:
    """Resolve token — accepts a string or a callable that returns a string."""
    if callable(token):
        return token()
    return token or EM_ACCESS_TOKEN


def retrieve_chunks(query: str, token: str | Callable[[], str] = "", top_k: int = RETRIEVAL_FETCH_K) -> list[dict]:
    """Call EM retrieval endpoint and return raw chunks."""
    headers = {
        "Authorization": f"Bearer {_resolve_token(token)}",
        "Content-Type": "application/json",
        "tenant-id": EM_TENANT_ID,
        "classification-context": EM_CLASSIFICATION_CONTEXT,
        "language": EM_LANGUAGE,
    }

    payload = {
        "search_query": query,
        "chunk_limit": top_k,
    }

    resp = requests.post(
        f"{EM_BASE_URL}/v1/retrieval",
        headers=headers,
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json().get("chunks", [])


def retrieve(
    query: str,
    *,
    token: str | Callable[[], str] = "",
    use_llm_optimizer: bool = True,
    use_llm_selection: bool = True,
    use_relevance_check: bool = True,
    api_key: str = "",
) -> SelectionResult:
    """Full retrieval pipeline.

    0. Check if query is relevant to ARC data
    1. Optimize query via LLM
    2. Retrieve from EM (multiple sub-queries if decomposed)
    3. Select entities + load companion data
    """
    # Step 0: Relevance detection
    if use_relevance_check and not is_arc_relevant(query, use_llm=True):
        log.info("Query not relevant to ARC: '%s'", query[:60])
        return SelectionResult(
            entities=[],
            chunks=[],
            metadata={
                "query_original": query,
                "arc_relevant": False,
                "selection_method": "none",
                "content_types_hit": [],
            },
        )

    # Step 1: Query optimization
    sub_queries = optimize_query(query, use_llm=use_llm_optimizer, api_key=api_key)
    # Always include the original query alongside optimized versions to prevent
    # regression when the optimizer dilutes exact entity name matches.
    if use_llm_optimizer and query.strip() not in sub_queries:
        sub_queries = [query.strip()] + sub_queries
    log.info("Search queries: %s", sub_queries)

    # Step 2: Retrieve chunks (merge if multiple sub-queries, deduplicate)
    all_chunks: list[dict] = []
    seen_ids: set[str] = set()

    for sq in sub_queries:
        chunks = retrieve_chunks(sq, token=token)
        for chunk in chunks:
            cid = chunk.get("chunk_id", "")
            if cid not in seen_ids:
                seen_ids.add(cid)
                all_chunks.append(chunk)

    log.info("Retrieved %d unique chunks across %d sub-queries", len(all_chunks), len(sub_queries))

    # Step 3: Selection + companion loading
    result = select_entities(query, all_chunks, use_llm=use_llm_selection, api_key=api_key)

    # Add query metadata
    result.metadata["query_original"] = query
    result.metadata["sub_queries"] = sub_queries
    result.metadata["arc_relevant"] = True

    return result


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="End-to-end ARC retrieval")
    parser.add_argument("--query", required=True, help="User query")
    parser.add_argument("--token", help="EM access token")
    parser.add_argument("--no-llm-optimizer", action="store_true", help="Skip query optimization")
    parser.add_argument("--no-llm-selection", action="store_true", help="Skip LLM entity selection")
    args = parser.parse_args()

    result = retrieve(
        args.query,
        token=args.token or "",
        use_llm_optimizer=not args.no_llm_optimizer,
        use_llm_selection=not args.no_llm_selection,
    )

    print(f"\n{'='*60}")
    print(f"Query: {args.query}")
    print(f"Sub-queries: {result.metadata.get('sub_queries')}")
    print(f"Selection method: {result.metadata.get('selection_method')}")
    print(f"Content types hit: {result.metadata.get('content_types_hit')}")
    print(f"Total candidates: {result.metadata.get('total_candidates')}")
    print(f"\nSelected entities ({len(result.entities)}):")

    for entity in result.entities:
        print(f"  [{entity.entity_type}] {entity.slug} (confidence: {entity.confidence:.1f}%)")
        if entity.companion_data:
            if entity.entity_type == "solution":
                print(f"    Name: {entity.companion_data.get('name')}")
                print(f"    Assets: {entity.companion_data.get('asset_summary', {}).get('total', 0)}")
                print(f"    Deep link: {entity.companion_data.get('deep_link', '')[:80]}...")
            elif entity.entity_type == "asset":
                print(f"    Name: {entity.companion_data.get('name')}")
                print(f"    Platform: {entity.companion_data.get('platform')}")
                print(f"    Solutions: {entity.companion_data.get('solutions', [])[:5]}")

    print(f"\nTop 5 chunks:")
    for chunk in result.chunks[:5]:
        print(f"  [{chunk.get('similarity_percentage', 0):.1f}%] {chunk.get('source_id')} / {chunk.get('file_name', '')}")
        text = chunk.get("chunk_text", "")[:200]
        print(f"    {text}...")


if __name__ == "__main__":
    main()
