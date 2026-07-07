# `POST` `/v1/ingestions`

_Source: `src/reinvention_ai_enterprise_memory/app.py:291` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::create_ingestion`_

**Unified document ingestion endpoint with Kafka-based asynchronous processing**

**Processing Mode:**
    - **All files (single or multiple)**: Asynchronous Kafka-based processing
      - Upload documents to MinIO
      - Publish events to Kafka (3 partitions, distributed by tenant_id)
      - Return batch_id immediately with PENDING status
      - Background consumers (3 instances) process documents concurrently:
        * Download from MinIO
        * Parse and chunk document
        * Generate embeddings (LiteLLM with team isolation)
        * Store in Milvus vector database
        * Update status to COMPLETED in PostgreSQL

    **Benefits:**
    - Non-blocking API response (<1 second)
    - Parallel processing via 3 Kafka consumers
    - Horizontal scalability (add more partitions/consumers)
    - Fault tolerance (at-least-once delivery with Redis idempotency)
    - Consistent processing path for all uploads

    **Versioning & Amendment Flow:**
    - **New Documents (no document_id):** Each file gets a unique document_id (version 0)
    - **Amendments - Option 1 (Recommended): JSON Mapping**
      - Provide document_mapping with explicit filename-to-ID mapping
      - Example: document_mapping='[{"filename":"contract.pdf","document_id":"uuid-1"},{"filename":"new.pdf","document_id":null}]'
      - Eliminates position-based ambiguity, safer for bulk amendments
    - **Amendments - Option 2 (Legacy): Position-Based**
      - Provide comma-separated document_id matching file order
      - Example: files=[file1.pdf, file2.pdf], document_id="uuid-1,uuid-2"
      - Files must be in exact order matching document IDs
    - System marks old chunks as non-latest and creates new versions
    - Retrieval automatically returns only latest version

    Args:
        files: Document file(s) to ingest (multipart/form-data)
        tenant_id: Tenant identifier (header, e.g., EMtenant1)
        classification_context: Classification context (header, e.g., SOP)
        language: Language code (header, e.g., EN)
        ingestion_id: Batch-level tracking ID (auto-generated if not provided)
        document_id: [LEGACY] Comma-separated document ID(s) for amendments (optional)
        document_mapping: JSON array with explicit filename-to-document_id mapping (recommended)
        source_id: Optional source/use case identifier (form field)
        batch_mode: Deprecated - all uploads use batch mode (optional)

    Returns:
        IngestionResponse: Response with batch_id and document statuses
            - status: PENDING (processing happens asynchronously)
            - documents[]: List of uploaded files with initial metadata
            - Total count of successful/failed uploads to MinIO

**Tags:** `v1`

## Request body

Type: `bool | None`

## Responses

| Status | Type | Description |
|---|---|---|
| `200` | [`IngestionResponse`](../../data-model/ingestionresponse.md) | Successful response |
| `400` | — | Bad request |
| `404` | — | Not found |
| `500` | — | Internal server error |

## Raised exceptions
- `HTTPException(400)`
- `HTTPException(404)`
- `HTTPException(500)`

---

See also: [Sequence flow](../../flows/post__v1_ingestions.md) — call-graph walk from this handler with participant attribution.
