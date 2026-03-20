"""Milvus hybrid search interface for when embeddings are available.

Uses dense + BM25 via RRFRanker for hybrid search.
Not callable without embeddings in Milvus.
"""

import logging

from pymilvus import AnnSearchRequest, MilvusClient, RRFRanker

from src.configuration.config import (
    COLLECTION_METHODS,
)

logger = logging.getLogger(__name__)


def hybrid_search(
    client: MilvusClient,
    query_embedding: list[float],
    query_text: str = "",
    collection: str = COLLECTION_METHODS,
    top_k: int = 20,
    filter_expr: str = "",
    output_fields: list[str] | None = None,
) -> list[dict]:
    """Hybrid search: dense + BM25 via RRFRanker.

    Args:
        client: Milvus client.
        query_embedding: Dense query vector (dim=1024).
        query_text: Raw query text for BM25 sparse search. If empty, falls back
            to dense-only search for backward compatibility.
        collection: Collection name.
        top_k: Number of results.
        filter_expr: Milvus filter expression (e.g., 'method_group == "Discovery"').
        output_fields: Fields to return.

    Returns:
        List of result dicts with requested fields + distance.
    """
    if output_fields is None:
        output_fields = [
            "chunk_id", "nid", "bundle", "title", "text", "section_type",
            "method_group", "is_variant", "parent_nid",
        ]

    # Dense search request — ef must be >= top_k for HNSW
    ef = max(128, top_k)
    dense_req = AnnSearchRequest(
        data=[query_embedding],
        anns_field="dense_vector",
        param={"metric_type": "IP", "params": {"ef": ef}},
        limit=top_k,
        expr=filter_expr if filter_expr else None,
    )

    reqs = [dense_req]

    # Add BM25 sparse search when query text is provided
    if query_text:
        sparse_req = AnnSearchRequest(
            data=[query_text],
            anns_field="sparse_vector",
            param={"metric_type": "BM25"},
            limit=top_k,
            expr=filter_expr if filter_expr else None,
        )
        reqs.append(sparse_req)

    results = client.hybrid_search(
        collection_name=collection,
        reqs=reqs,
        ranker=RRFRanker(),
        limit=top_k,
        output_fields=output_fields,
    )

    flat_results = []
    for hits in results:
        for hit in hits:
            d = hit.entity.to_dict()
            entity = d.get("entity", {})
            flat = {**entity, "chunk_id": d["chunk_id"], "distance": hit.distance}
            flat_results.append(flat)
    return flat_results


def search_by_nid(
    client: MilvusClient,
    nid: int,
    section_type: str | None = None,
    collection: str = COLLECTION_METHODS,
) -> list[dict]:
    """Scalar filter retrieval by nid — no vector search needed."""
    filter_expr = f"nid == {nid}"
    if section_type:
        filter_expr += f' && section_type == "{section_type}"'

    results = client.query(
        collection_name=collection,
        filter=filter_expr,
        output_fields=[
            "chunk_id", "nid", "bundle", "title", "text", "section_type",
            "method_group",
        ],
    )
    return results


def batch_search_by_nids(
    client: MilvusClient,
    nids: list[int],
    section_type: str | None = None,
    collection: str = COLLECTION_METHODS,
) -> list[dict]:
    """Batch scalar retrieval for multiple nids."""
    if not nids:
        return []

    nid_list = ", ".join(str(n) for n in nids)
    filter_expr = f"nid in [{nid_list}]"
    if section_type:
        filter_expr += f' && section_type == "{section_type}"'

    results = client.query(
        collection_name=collection,
        filter=filter_expr,
        output_fields=[
            "chunk_id", "nid", "bundle", "title", "text", "section_type",
            "method_group",
        ],
    )
    return results


def search_by_method_group(
    client: MilvusClient,
    query_embedding: list[float],
    method_group: str,
    query_text: str = "",
    top_k: int = 20,
    collection: str = COLLECTION_METHODS,
) -> list[dict]:
    """Scoped hybrid search within a method group."""
    filter_expr = f'method_group == "{method_group}"'
    return hybrid_search(
        client=client,
        query_embedding=query_embedding,
        query_text=query_text,
        collection=collection,
        top_k=top_k,
        filter_expr=filter_expr,
    )
