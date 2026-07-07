# `POST` `/v1/retrieval`

_Source: `src/reinvention_ai_enterprise_memory/app.py:858` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents`_

**Unified retrieve endpoint supporting multiple retrieval methods**

Retrieves similar chunks based on the tenant's configured retrieval method.
    Supports hybrid (vector + BM25), BM25 (keyword), and semantic (vector-only) search.

    The retrieval method is determined by:
    1. Checking the tenant's retrieval_method setting in tenant_config (hybrid, bm25, semantic)
    2. Defaults to hybrid if not configured

    When an ingestion_id is provided, the system automatically retrieves the latest version
    from PostgreSQL (using is_latest flag) to ensure only current document versions are returned.

    Args:
        request: RetrievalRequest with:
            - search_query (required): Natural language or keyword search query
            - ingestion_id (optional): Filter to specific document (latest version fetched automatically)
            - chunk_limit (optional): Results per page (default=10, max=100)
            - filter_criteria (optional): Similarity threshold and source_id filter
        tenant_id: Tenant identifier (header)
        classification_context: Classification context (header)
        language: Language code (header)

    Returns:
        RetrievalResponse with matching chunks based on configured retrieval method

    Note:
        LLM summary is always generated and included in retrieval response.
        The LLM model is configured per tenant in tenant_config.model_name field.

**Tags:** `v1`

## Request body

Type: `BackgroundTasks`

## Responses

| Status | Type | Description |
|---|---|---|
| `200` | [`RetrievalResponse`](../../data-model/retrievalresponse.md) | Successful response |
| `400` | — | Bad request |
| `404` | — | Not found |
| `500` | — | Internal server error |

## Raised exceptions
- `HTTPException(400)`
- `HTTPException(404)`
- `HTTPException(500)`

---

See also: [Sequence flow](../../flows/post__v1_retrieval.md) — call-graph walk from this handler with participant attribution.
