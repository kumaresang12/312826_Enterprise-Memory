# Enterprise Memory (EM) — Expert Knowledge Guide

> Branch: `feat/RIAI-000-milvus-spike` · Last updated: March 31, 2026

---

## 1. What the System Is

EM is a **multi-tenant document intelligence platform**. You upload documents → they get parsed, chunked, embedded, and stored in a vector DB → you query with natural language → it returns semantically similar chunks. It supports multiple tenants, languages, classification contexts, document versioning, and hybrid BM25+dense retrieval.

---

## 2. Repository Layout

```
src/reinvention_ai_enterprise_memory/
├── app.py                          ← FastAPI entry point; ALL HTTP routes live here
├── config/                         ← database.py (SQLAlchemy engine, session, get_table_name)
├── models/                         ← Pydantic models
│   ├── ingestion.py                ← IngestionStatus, DocumentInfo, IngestionResponse
│   ├── retrieval.py                ← RetrievalRequest, FilterCriteria, ChunkResult, RetrievalResponse
│   ├── project.py
│   └── tenant_config.py
├── repositories/                   ← SQLAlchemy queries
│   ├── ingestion_repository.py     ← Dynamic table CRUD (creates table per tenant/ctx/lang)
│   ├── tenant_config_repository.py ← Postgres table: tenant_configs
│   └── project_repository.py
├── services/                       ← Business logic (orchestrates adapters)
│   ├── ingestion_service.py        ← Creates DB record, sets up LiteLLM team
│   ├── kafka_consumer_service.py   ← Reads Kafka, downloads MinIO, chunks, embeds, stores Milvus
│   ├── retrieval_service.py        ← Embeds query, calls vector store, paginates results
│   ├── batch_ingestion_service.py  ← Multi-file batch ingestion coordinator
│   ├── method_one_selection_service.py ← LLM-based SA selection (Phase 2 retrieval)
│   ├── llm_answer_service.py       ← LLM answer generation
│   ├── llm_rerank_service.py       ← LLM reranking
│   ├── redis_cache_service.py
│   └── project_service.py
├── core/
│   ├── adapters/                   ← Infrastructure clients
│   │   ├── milvus_adapter.py       ← Collection lifecycle (create schema, BM25, indexes, drop)
│   │   ├── kafka_adapter.py        ← Kafka producer (publish_ingestion_event)
│   │   ├── minio_adapter.py        ← MinIO upload / download
│   │   ├── postgres_raw_adapter.py ← Raw psycopg2 queries
│   │   └── redis_adapter.py        ← Redis get/set/delete
│   ├── chunkers/                   ← 10 chunking strategies
│   │   ├── paragraph_chunker.py
│   │   ├── sentence_chunker.py
│   │   ├── heading_aware_chunker.py
│   │   ├── fixed_size_chunker.py
│   │   ├── semantic_chunker.py
│   │   ├── hierarchical_chunker.py
│   │   ├── meaningful_chunker.py
│   │   ├── recursive_chunker.py
│   │   ├── token_based_chunker.py
│   │   └── chunker_factory.py      ← picks strategy by name
│   ├── parsers/                    ← File type parsers
│   │   ├── fitz_parser.py          ← PDF (PyMuPDF)
│   │   ├── excel_parser.py
│   │   ├── powerpoint_parser.py
│   │   ├── html_parser.py
│   │   ├── image_vision_parser.py
│   │   ├── tesseract_parser.py     ← OCR
│   │   ├── multimodal_parser.py
│   │   └── parser_factory.py       ← picks parser by file extension
│   ├── processors/
│   │   ├── document_processor.py   ← ETLProcessor: parse → chunk → return [{chunk_text, ...}]
│   │   └── litellm_embedding.py    ← LiteLLMEmbeddingService: HTTP POST to LiteLLM proxy
│   ├── orchestrators/
│   │   ├── ingestion_orchestrator.py       ← wraps MinIO upload + Kafka publish
│   │   └── batch_ingestion_orchestrator.py
│   ├── vectorstores/
│   │   ├── milvus_vector_adapter.py    ← store_embeddings() → Milvus insert
│   │   ├── milvus_bm25_search.py       ← hybrid search: dense ANN + BM25 + RRF fusion
│   │   ├── postgres_vector_adapter.py
│   │   ├── aws_managed_postgres_vector_adapter.py
│   │   ├── vector_store_factory.py     ← strategy pattern: milvus / postgres / rds
│   │   └── base_vector_store.py
│   └── auth.py                     ← Keycloak JWT validation (JWKS)
└── utils/
    ├── validator.py                ← InputValidator (UUID / header sanitisation)
    ├── query_normalizer.py
    ├── retrieval_utils.py          ← resolve_collection_name, build_chunk_result, etc.
    ├── cache_metrics.py
    ├── litellm_team_info.py        ← LiteLLM team CRUD helpers
    ├── method_one_summaries.py
    └── validation_dependencies.py ← FastAPI Depends helpers for header validation
```

---

## 3. Ingestion Pipeline — End to End

```
Client
  │
  │  POST /v1/ingestions
  │  Headers: x-tenant-id, x-classification-context, x-language
  │           Authorization: Bearer <Keycloak JWT>
  │  Form:    files=<binary>, source_id=<optional>, ingestion_id=<optional>
  │           document_list=<JSON mapping: [{filename, document_id}]>  (for amendments)
  ▼
app.py → create_ingestion()
  1. Validate JWT via Keycloak                        (core/auth.py)
  2. Validate required headers                         (validate_ingestion_headers)
  3. Parse document_list or legacy document_id        (amendment vs new-doc routing)
  4. BatchIngestionService.process_batch_upload()
       ├── ingestion_service.create_ingestion_record()
       │     → INSERT into Postgres: {tenant}_{ctx}_{lang}_Ingestions
       │       Columns: ingestion_id, document_id, status=PENDING, version,
       │                is_latest, source_id, file_name, minio_path, ...
       │
       ├── ingestion_service._ensure_tenant_team()
       │     → LiteLLM: create team for tenant + generate API key (once, then cached)
       │
       ├── MinIO upload
       │     Path: {tenant_id}/{ctx}/{lang}/{ingestion_id}/{filename}
       │     Bucket: enterprise-memory-documents
       │
       └── kafka_producer.publish_ingestion_event()
             Topic: document.ingestion.events   (3 partitions, keyed by tenant_id)
             Payload:
               ingestion_id, document_id, tenant_id, ctx, lang,
               minio_path, filename, source_id, version,
               litellm_proxy_url, litellm_team_id, litellm_team_key,
               embedding_model, chunking_strategy
  5. Return IngestionResponse { status=PENDING }      ← < 1 second
  ▼
Kafka topic: document.ingestion.events
  ▼
KafkaConsumerService  (3 docker containers, at-least-once delivery)
  1. Poll Kafka → deserialize JSON event
  2. Postgres: status → PROCESSING
  3. Download file bytes from MinIO                   (asyncio.to_thread)
  4. ETLProcessor.process_document(bytes, filename, strategy)
       ├── parser_factory  → PDF/Excel/PPT/HTML/OCR
       └── chunker_factory → paragraph / sentence / heading_aware / etc.
           returns: [{chunk_text, chunk_id, page_number, ...}]
  5. LiteLLMEmbeddingService.generate_embeddings(chunk_texts)
       → POST {litellm_proxy_url}/v1/embeddings
         { model: "ollama-embeddings", input: [...] }
       → LiteLLM proxy → Ollama:11434 → mxbai-embed-large
       → returns: [[1024 floats], ...]
  6. Attach embeddings to chunks, set topic_id=0
  7. VectorStoreFactory.create_adapter("milvus")
       → MilvusVectorAdapter.store_embeddings(chunks, tenant_id, ctx, lang, ...)
            ├── milvus_adapter.create_collection(name, dim=1024)
            │     if first time — creates schema + BM25 function + indexes
            └── Insert rows into Milvus collection
  8. Postgres: status → COMPLETED, total_chunks=N
  ▼
Milvus collection holds dense + sparse vectors for all chunks.
```

### Ingestion Environment Variables

| Variable | Purpose |
|---|---|
| `LITELLM_PROXY_URL` | LiteLLM proxy base URL (e.g. `http://litellm-proxy:4000`) |
| `LITELLM_EMBEDDING_MODEL` | Model alias (locally: `ollama-embeddings`) |
| `LITELLM_API_KEY` | Master LiteLLM API key |
| `MINIO_BUCKET_DOCUMENTS` | MinIO bucket name |
| `KAFKA_BROKERS` | Kafka broker list |
| `KAFKA_TOPIC_INGESTION` | Ingestion topic name |
| `VECTOR_STORE_TYPE` | `milvus` \| `postgres` \| `aws_managed_postgres` |
| `MILVUS_URL` / `MILVUS_TOKEN` | Milvus connection |
| `POSTGRES_HOST/PORT/DB/USER/PASSWORD` | PostgreSQL connection |

---

## 4. Retrieval Pipeline — End to End

```
Client
  │
  │  POST /v1/retrieval
  │  Headers: x-tenant-id, x-classification-context, x-language
  │           Authorization: Bearer <Keycloak JWT>
  │  Body: {
  │    search_query:          "What are the steps to implement SAP Core?",
  │    chunk_limit:           10,         // per page
  │    next_token:            1,          // page number (1-based, max 100)
  │    source_id:             "sap-core", // scopes to project collection if set
  │    method_one_retrieval:  false,      // LLM-based SA selection
  │    filter_criteria: { similarity_percentage: 15.0, source_id: null }
  │  }
  ▼
app.py → retrieve_documents()
  1. Validate JWT + headers
  2. resolve_collection_name()
       Standard:       _{tenant}_{ctx}_{lang}_embeddings
       Project-scoped: _{tenant}_{ctx}_{lang}_PR_XXXXXX_XX  (when source_id given)
  3. Check Redis cache → return cached result if hit
  4. RetrievalService.search(tenant_id, ctx, lang, request)
       a. tenant_config_repository.get_tenant_config(tenant_id, ctx)
          → load tenant's: embedding_model_id, litellm_proxy_url, litellm_team_key
       b. LiteLLMEmbeddingService.generate_embedding(search_query)
          → single query vector [1024 floats]
       c. VectorStoreFactory.create_adapter(VECTOR_STORE_TYPE) → MilvusVectorAdapter
       d. vector_store.search_similar_chunks(
              query_embedding, limit, threshold, source_id, version=-1)
            └── MilvusBM25SearchAdapter.search(collection, query, k, mode="hybrid")
                  Dense:  AnnSearchRequest on dense_vector   (IP metric)
                  Sparse: AnnSearchRequest on sparse_vector  (BM25 metric, raw query string)
                  Fuse:   RRFRanker (Reciprocal Rank Fusion)
                  Returns: [{text, chunk_id, ingestion_id, doc_id, version, score}, ...]
       e. Filter by similarity threshold
       f. Paginate: start = (next_token-1) * chunk_limit
       g. Build ChunkResult list
  5. If method_one_retrieval=true:
       MethodOneSASelectionService → LLM picks best SA from top-K chunks
  6. Cache result in Redis
  7. Return RetrievalResponse {
       search_query, total_results, chunks: [{
         chunk_id, chunk_text, file_name, source_id,
         cosine_similarity, similarity_percentage, ingestion_id
       }],
       metadata: { retrieval_method, latency_ms, ... }
     }
```

### Retrieval Request Parameters

| Field | Default | Meaning |
|---|---|---|
| `chunk_limit` | 10 | chunks per page (max 100) |
| `next_token` | 1 | page number, 1-based (max 100) |
| `similarity_percentage` | 15.0 | minimum cosine sim × 100 |
| `source_id` | null | scopes search to project collection |
| `method_one_retrieval` | false | triggers LLM SA selector on top-K |
| `version` | -1 | -1 = latest versions only |
| `ingestion_id` | null | filter to a specific upload batch |
| `document_id` | null | filter to a specific file within a batch |

---

## 5. Multi-Tenancy & Dynamic Tables

Every `(tenant_id, classification_context, language)` triplet gets its own:

| Resource | Naming Pattern | Example |
|---|---|---|
| Postgres table | `{tenant}_{ctx}_{lang}_Ingestions` | `emtenant1_method1_en_Ingestions` |
| Milvus collection | `_{tenant}_{ctx}_{lang}_embeddings` | `_emtenant1_method1_en_embeddings` |
| Project collection | `_{tenant}_{ctx}_{lang}_PR_XXXXXX_XX` | `_emtenant1_method1_en_PR_141644_03` |
| LiteLLM team | tenant_id | `emtenant1` |

Tables are **created automatically on first ingest** — no DDL migrations needed.

---

## 6. Milvus Collection Schema

```python
Fields:
  id              INT64             PK, auto_id=True
  ingestion_id    VARCHAR(256)      indexed  ← batch-level ID
  document_id     VARCHAR(256)      indexed  ← per-file ID
  version         INT64             indexed  ← 0=first, increments on amendment
  tenant_id       VARCHAR(256)      indexed
  chunk_id        INT64
  dense_vector    FLOAT_VECTOR(1024)         ← semantic embedding (mxbai / Cohere)
  sparse_vector   SPARSE_FLOAT_VECTOR        ← BM25 sparse tokens (auto-populated)
  text            VARCHAR(65535)             enable_analyzer=True, enable_match=True
  metadata        JSON                       {file_name, source_id, page_number, ...}
  created_at      INT64

BM25 Function:
  name="bm25_text_to_sparse"
  type=FunctionType.BM25
  input="text"  →  output="sparse_vector"
  ← Milvus tokenises + computes BM25 weights automatically on insert

Indexes:
  dense_vector:   FLAT, metric_type=IP   (inner product ≈ cosine for normalised vectors)
  sparse_vector:  SPARSE_INVERTED_INDEX, metric_type=BM25

Project collections add one extra field:
  project_id      VARCHAR(256)      indexed
```

> **Critical:** If you create a collection without the BM25 function (e.g. legacy empty collection), retrieval will warn and fail hybrid search. Fix: drop the collection and re-create via the app's `milvus_adapter.create_collection()` — it adds the function automatically.

---

## 7. LiteLLM as the Embedding Gateway

```
App / Kafka Consumer
    │
    │  POST /v1/embeddings
    │  { model: "ollama-embeddings", input: ["text1", ...] }
    ▼
LiteLLM Proxy  (litellm-proxy container, port 4000)
    │  reads dev_setup/litellm.yaml
    │  model_list entry: ollama-embeddings → ollama/mxbai-embed-large
    ▼
Ollama  (host machine, port 11434)
    │  model: mxbai-embed-large
    ▼
Returns: [[1024 floats], ...]
```

**Team isolation**: Each tenant gets a LiteLLM **team** + **API key** (`litellm_team_key`). The consumer uses `litellm_team_key` (not the master key) for tenant-level cost tracking and rate limiting.

**Swapping models**: change `dev_setup/litellm.yaml` + `LITELLM_EMBEDDING_MODEL` env var → no app code changes needed.

---

## 8. Kafka Architecture

| Config | Value |
|---|---|
| Ingestion topic | `document.ingestion.events` |
| DLQ topic | `document.ingestion.dlq` |
| Consumer group | `enterprise-memory-ingestion-group` |
| Partitions | 3 (partitioned by `tenant_id`) |
| Consumer instances | 3 Docker containers |
| Offset commit | Manual (at-least-once delivery) |
| Max poll records | 5 per cycle |
| Retry logic | 3 retries with exponential backoff → DLQ |
| Idempotency | Redis dedup (prevents double-processing on retry) |

---

## 9. Versioning & Amendment Flow

```
New document (no document_id):
  → version=0, is_latest=TRUE
  → Milvus: insert all chunks with version=0

Amendment (document_id provided):
  → version++ (e.g. version=1), is_latest=TRUE
  → Postgres: old row is_latest=FALSE
  → Milvus: insert new chunks with version=1
             old chunks (version=0) remain but are excluded from retrieval
             (retrieval uses version=-1 → filters to is_latest=TRUE via Postgres lookup)
```

Two amendment modes:
- **JSON Mapping (recommended)**: `document_list='[{"filename":"doc.pdf","document_id":"uuid"}]'`
- **Legacy positional**: `document_id="uuid1,uuid2"` (must match file order)

---

## 10. Authentication

```
Every API request:
  Authorization: Bearer <JWT>

Validation path:
  core/auth.py → TokenClaims = get_token_claims(token)
    → fetch JWKS from Keycloak: {KEYCLOAK_SERVER_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs
    → verify signature, expiry, audience

Local dev env vars:
  KEYCLOAK_SERVER_URL = https://dev01.riai-le.accenture.com
  KEYCLOAK_REALM      = riai-sec
  KEYCLOAK_AUDIENCE   = canvas-backend-core

Token source: Canvas login → copy JWT → echo "Bearer ..." > .token
Token TTL: ~5 minutes → refresh before long test runs
```

---

## 11. Branch `feat/RIAI-000-milvus-spike` — What Was Changed

Single commit `2dcf396` on top of the `dev` base.

### Modified files

| File | Change |
|---|---|
| `dev_setup/litellm.yaml` | Added `ollama-embeddings` model entry → routes to local Ollama (no AWS creds needed) |
| `.gitignore` | Added `.token` (JWT) and `spikes/local_milvus_methodone/method_one_local.db` |

### New files (all in `spikes/local_milvus_methodone/`)

| File | Purpose |
|---|---|
| `import_method_one.py` | Imports 27 SA summaries directly into Milvus Lite (bypass API, scratch testing) |
| `ingest_plans.py` | Converts 27 `method_one_plans/*.json` → `.txt` → POST `/v1/ingestions` |
| `query_method_one.py` | Local Milvus Lite query utilities |
| `run_retrieval_tests.py` | Test queries against POST `/v1/retrieval` using Keycloak token |
| `SESSION_REPORT.md` | Full narrative of the session |
| `COMMANDS.md` / `COMMANDS_WITH_OUTPUT.md` | All commands + raw terminal output for reproducibility |

### `dev_setup/litellm.yaml` addition

```yaml
- model_name: ollama-embeddings
  litellm_params:
    model: ollama/mxbai-embed-large
    api_base: http://host.docker.internal:11434
```

---

## 12. What Was Done End-to-End (Session Summary)

1. **Stack up**: launched full docker-compose via Colima — app, kafka×3, postgres, redis, minio, milvus-standalone, litellm-proxy, litellm-db
2. **Embedding model**: registered `ollama-embeddings` in LiteLLM via API, then persisted in YAML
3. **Auth fix**: updated `KEYCLOAK_*` env vars to match Canvas token audience/issuer
4. **Ingest summaries**: POSTed 27 `.txt` summary files → Kafka → consumer → 1024-dim embeddings → Milvus
5. **BM25 fix**: discovered collection was created without BM25 function → dropped collection via pymilvus → recreated through app adapter → confirmed `bm25_text_to_sparse` present
6. **Ingest plans**: converted 27 `method_one_plans/*.json` → plain text → POSTed via `ingest_plans.py` → ~5,267 total vectors in Milvus
7. **Retrieval validated**: POST `/v1/retrieval` returned `sap-core-plan` chunks at **~79% similarity**, latency **~237ms**

---

## 13. Quick-Reference curl Commands

```bash
# Save a fresh token
echo "Bearer eyJ..." > .token

# Ingest a file
curl -X POST http://localhost:8000/v1/ingestions \
  -H "Authorization: $(cat .token)" \
  -H "x-tenant-id: emtenant1" \
  -H "x-classification-context: method1" \
  -H "x-language: en" \
  -F "files=@myfile.txt" \
  -F "source_id=sap-core"

# Ingest multiple files
curl -X POST http://localhost:8000/v1/ingestions \
  -H "Authorization: $(cat .token)" \
  -H "x-tenant-id: emtenant1" \
  -H "x-classification-context: method1" \
  -H "x-language: en" \
  -F "files=@file1.txt" \
  -F "files=@file2.txt"

# Check ingestion status
curl -s \
  -H "Authorization: $(cat .token)" \
  -H "x-tenant-id: emtenant1" \
  -H "x-classification-context: method1" \
  -H "x-language: en" \
  "http://localhost:8000/v1/ingestions/<ingestion_id>" | jq .

# Retrieve chunks (standard)
curl -s -X POST http://localhost:8000/v1/retrieval \
  -H "Authorization: $(cat .token)" \
  -H "x-tenant-id: emtenant1" \
  -H "x-classification-context: method1" \
  -H "x-language: en" \
  -H "Content-Type: application/json" \
  -d '{
    "search_query": "What are the steps to implement SAP Core?",
    "chunk_limit": 5,
    "filter_criteria": { "similarity_percentage": 15 }
  }' | jq .

# Retrieve with Method One SA selection
curl -s -X POST http://localhost:8000/v1/retrieval \
  -H "Authorization: $(cat .token)" \
  -H "x-tenant-id: emtenant1" \
  -H "x-classification-context: method1" \
  -H "x-language: en" \
  -H "Content-Type: application/json" \
  -d '{
    "search_query": "SAP implementation approach",
    "chunk_limit": 10,
    "method_one_retrieval": true,
    "filter_criteria": { "similarity_percentage": 15 }
  }' | jq .
```

---

## 14. Component One-Liners (Mental Model)

| Component | Role |
|---|---|
| `app.py` | Front door: validates JWT + headers, delegates to services, returns HTTP responses |
| `IngestionService` | Creates the Postgres row and the LiteLLM team; never touches file bytes |
| `KafkaConsumerService` | The actual worker: downloads MinIO → chunks → embeds → stores Milvus → updates status |
| `IngestionOrchestrator` | Lower-level helper wrapping MinIO upload + Kafka publish |
| `MilvusAdapter` | Collection lifecycle: create schema with BM25 function, indexes, drop |
| `MilvusVectorAdapter` | Translates `store_embeddings(chunks)` into Milvus inserts; also queries Postgres for version info |
| `MilvusBM25SearchAdapter` | Runs hybrid search: dense ANN + BM25 sparse + RRF fusion |
| `LiteLLMEmbeddingService` | HTTP client: POST to LiteLLM proxy → returns `[[float, ...], ...]` |
| `VectorStoreFactory` | Strategy pattern: `milvus` / `postgres` / `aws_managed_postgres` / `rds` |
| `IngestionRepository` | All Postgres CRUD; dynamically names tables per `(tenant, ctx, lang)` |
| `TenantConfigRepository` | Reads tenant settings (embedding model, LiteLLM URL, team key) from `tenant_configs` table |
| `ETLProcessor` | parse → chunk → return list of chunk dicts; self-contained, no network calls |
| `VectorStoreFactory` | `create_adapter(VECTOR_STORE_TYPE)` → returns the right adapter class |

---

## 15. Retrieval Pipeline — Full End-to-End Deep Dive

> Based on a live call: `POST /v1/retrieval` with query `"What are the steps to implement SAP Core?"` · tenant `emtenant1` · context `method1` · April 1 2026

### 15.1 Live Response (Annotated)

```json
{
  "search_query": "What are the steps to implement SAP Core?",
  "total_results": 5,           // total candidates after threshold filter
  "current_page": 1,
  "chunks_per_page": 5,         // your chunk_limit request param
  "total_pages": 1,
  "chunks": [...],              // see §15.5 for field-by-field breakdown
  "metadata": {
    "retrieval_method": "semantic",       // from tenant_config.retrieval_method
    "default_top_k": 10,                  // RETRIEVAL_DEFAULT_TOP_K env var (rounded to multiple of 5)
    "effective_top_k": 5,                 // = chunk_limit you sent
    "candidate_k": 5,                     // max(5, round(5 * multiplication_factor=1.0))
    "multiplication_factor": 1.0,         // tenant_config.retrieval_multiplication_factor
    "llm_reranked": false,                // tenant_config.rerank_chunks = false
    "cache_hit": false,                   // Redis miss on this query
    "cache_lookup_latency_ms": 0.25,
    "retrieval_latency_ms": 212.31        // Milvus round-trip including embedding generation
  }
}
```

---

### 15.2 Step-by-Step Pipeline

```
POST /v1/retrieval
│
├── STEP 1 — AUTH
│   └── Keycloak JWT verified: kid=XkD7, aud=canvas-backend-core, realm=riai-sec
│       App fetches JWKS from Keycloak on first request; cached in-process.
│       Restart app to force JWKS refresh if key is rotated.
│
├── STEP 2 — INPUT SANITATION
│   ├── InputValidator.validate_search_query()   → strips XSS / SQLi patterns
│   └── QueryNormalizer.normalize_query()        → lowercase, strip punctuation
│       "What are the steps to implement SAP Core?"
│       → "what are the steps to implement sap core"
│       (normalised query used for embedding AND Redis cache key)
│
├── STEP 3 — TENANT CONFIG LOOKUP  (Postgres → tenant_configs table)
│   ├── retrieval_method          = "semantic"
│   ├── embedding_model_id        = "ollama-embeddings"
│   ├── rerank_chunks             = false
│   └── retrieval_multiplication_factor = 1.0
│
├── STEP 4 — PAGINATION MATH
│   ├── effective_top_k = chunk_limit                         = 5
│   ├── candidate_k     = max(5, round(5 * 1.0))             = 5
│   └── (if next_token > 1: candidate_k = max(k, 5 * next_token))
│       Ensures enough candidates for all pages up to the requested one.
│
├── STEP 5 — REDIS CACHE CHECK
│   ├── Cache key = sha256(tenant + ctx + lang + normalised_query +
│   │                      method + top_k + ingestion_id + version + source_id + rerank)
│   ├── Append ":m1" suffix when method_one_retrieval=true
│   ├── TTL = CACHE_TTL_SECONDS (default 3600 = 1 hour)
│   └── HIT  → return cached chunks immediately (no Milvus call)
│       MISS → continue to step 6
│
├── STEP 6 — QUERY EMBEDDING  (LiteLLM proxy → Ollama)
│   ├── POST http://litellm:4000/embeddings
│   │   model: "ollama-embeddings" → routes to ollama/mxbai-embed-large
│   │   at http://host.docker.internal:11434
│   ├── Input: normalised query string
│   └── Output: float[1024]  (L2-normalised; inner-product = cosine)
│
├── STEP 7 — MILVUS SEARCH  (branches on retrieval_method)
│   │
│   ├── [SEMANTIC — current config]
│   │   File: milvus_adapter._search_hybrid_pymilvus()
│   │   ├── Collection:  _emtenant1_method1_en_embeddings
│   │   ├── Index type:  FLAT  (exact exhaustive scan — 100% recall, O(n))
│   │   ├── Vector field: dense_vector  (FLOAT_VECTOR, dim=1024)
│   │   ├── Metric:      IP  (inner product; equals cosine for L2-normed vectors)
│   │   ├── nprobe=10    (ignored by FLAT; would matter for IVF_* indexes)
│   │   ├── Filter expr: None  (no ingestion_id or version filter in this call)
│   │   └── Fetch limit: candidate_k × 10 = 50  (over-fetch for version dedup)
│   │
│   └── [HYBRID — when retrieval_method=hybrid]
│       File: milvus_bm25_search.hybrid_search()
│       ├── sparse_req: AnnSearchRequest(query_text, sparse_vector, BM25)
│       │   BM25 sparse vectors are auto-populated at insert time via Milvus
│       │   built-in Function(BM25, input=text, output=sparse_vector)
│       ├── dense_req:  AnnSearchRequest(embedding, dense_vector, IP)
│       ├── Primary fusion: RRFRanker() — Reciprocal Rank Fusion
│       │   score_RRF = Σ 1/(k + rank_i)  where k=60 (Milvus default)
│       └── Secondary fusion (client-side weighted):
│           score = 0.6 × (dense_norm) + 0.4 × (sparse_norm)
│           where norm = (raw - min) / (max - min) per result set
│
├── STEP 8 — VERSION DEDUP  (always applied when no ingestion_id filter)
│   ├── For each Milvus hit: base_ingestion_id = ingestion_id.split("_v")[0]
│   ├── Track max(version) per base_ingestion_id across all 50 fetched hits
│   └── Discard any hit where version < max for its ingestion series
│       → ensures you always see the LATEST re-ingestion of each source doc
│
├── STEP 9 — THRESHOLD FILTER
│   └── Discard hits where score < (similarity_percentage / 100)
│       You sent 0 → no filtering → all results kept
│       Useful values: 0.5 (moderate), 0.7 (high confidence only)
│
├── STEP 10 — SORT + TRUNCATE
│   └── Sort remaining by score DESC → take first candidate_k
│
├── STEP 11 — OPTIONAL LLM RERANK  (rerank_chunks=false → SKIPPED here)
│   └── LLMRerankService.rerank_chunks()
│       Calls the configured LLM with each chunk + query, asks for a relevance
│       score, then re-orders candidate_k results before pagination.
│       Enabled by setting tenant_config.rerank_chunks = true.
│
├── STEP 12 — PAGINATION SLICE
│   ├── page_start = (next_token - 1) × chunk_limit  = 0
│   └── final_chunks = sorted_results[0 : 5]
│
├── STEP 13 — OPTIONAL LLM ANSWER  (if tenant_config.model_name is set)
│   └── LLMAnswerService.generate_answer()
│       Passes query + final_chunks to LLM → synthesises llm_response field
│       (Not present in the live response above → model_name not configured)
│
├── STEP 14 — OPTIONAL METHOD ONE SA SELECTION  (method_one_retrieval=false → SKIPPED)
│   └── MethodOneSASelectionService.select_sa()
│       Phase 2 of Method One retrieval: LLM picks the best Solution Approach
│       from the returned chunks, then loads that SA's full plan steps.
│       Returned as selected_sa + sa_plan fields.
│
├── STEP 15 — REDIS CACHE WRITE
│   └── Stores ALL candidate_k results (not just the current page)
│       So page 2 of the same query is a cache hit with no Milvus call.
│
└── STEP 16 — HTTP RESPONSE
    └── RetrievalResponse with chunks, pagination, metadata
```

---

### 15.3 The Two Search Algorithms

**Semantic (current config — `retrieval_method=semantic`):**

$$\text{score}(q, c) = \vec{q} \cdot \vec{c}$$

Because `mxbai-embed-large` outputs L2-normalised vectors, the inner product equals cosine similarity.  
A score of 0.75–0.78 (as seen in the live call) means the query and chunk vectors are ~75–78% aligned in 1024-dimensional space.

**Hybrid (`retrieval_method=hybrid`):**

Two separate ANN searches run in parallel:

| Pass | Field | Metric | What it finds |
|---|---|---|---|
| Dense | `dense_vector` | IP (cosine) | Semantically similar chunks |
| Sparse | `sparse_vector` | BM25 | Keyword-matching chunks |

Then **Reciprocal Rank Fusion** merges their ranked lists:

$$\text{score}_\text{RRF}(d) = \sum_{i \in \{\text{dense, sparse}\}} \frac{1}{k + \text{rank}_i(d)}, \quad k = 60$$

Then client-side **weighted linear combination** of min-max normalised scores:

$$\text{score}_\text{final} = 0.6 \cdot \hat{s}_\text{dense} + 0.4 \cdot \hat{s}_\text{sparse}$$

where $\hat{s} = \frac{s - s_\min}{s_\max - s_\min}$

---

### 15.4 Milvus Collection Schema

Collection name: `_emtenant1_method1_en_embeddings`

| Field | Type | Notes |
|---|---|---|
| `id` | INT64 (PK, auto) | Milvus internal row ID |
| `ingestion_id` | VARCHAR(256) | Batch UUID from Postgres; indexed |
| `document_id` | VARCHAR(256) | Per-document UUID; indexed |
| `version` | INT64 | Increments on re-ingestion; indexed |
| `tenant_id` | VARCHAR(256) | `emtenant1`; indexed |
| `chunk_id` | INT64 | 0-based position within ingestion |
| `dense_vector` | FLOAT_VECTOR(1024) | L2-normalised mxbai-embed-large output |
| `sparse_vector` | SPARSE_FLOAT_VECTOR | Auto-populated by Milvus BM25 function |
| `text` | VARCHAR(65535) | Raw chunk text (enable_analyzer=true) |
| `metadata` | JSON | `{file_name, source_id, content_source, page_number, topic_id, topic_name}` |
| `created_at` | INT64 | Unix timestamp ms |

**Indexes:**

| Field | Index type | Metric | Notes |
|---|---|---|---|
| `dense_vector` | FLAT | IP | Exact scan; use HNSW at >100k vectors |
| `sparse_vector` | SPARSE_INVERTED_INDEX | BM25 | Only used in hybrid mode |

---

### 15.5 Every Chunk Response Field Explained

```json
{
  "chunk_id": "12",                     → Milvus chunk_id as string; position 12 within the ingestion
  "chunk_text": "In the context of...", → Verbatim stored paragraph text
  "file_name": "sap-core-plan.txt",     → metadata.file_name set at ingestion
  "source_id": "sap-core-plan",         → source_id form param sent with POST /v1/ingestions
  "topic_name": "General",              → BERTopic label assigned during chunking (§8 of guide)
  "cosine_similarity": 0.7778,          → Raw Milvus IP distance (= cosine for normed vectors)
  "similarity_percentage": 77.77,       → cosine_similarity × 100
  "ingestion_id": "58ec031f-...",       → Links back to Postgres emtenant1_method1_en_Ingestions row
}
```

`topic_id` and `page_number` are `null` for plain-text plan files (topic modelling assigned cluster 0 = "General"; .txt has no page concept).

---

### 15.6 Pagination Mechanics

| Param | What it does |
|---|---|
| `next_token` | Page number (1-based). `next_token=1` → first page, `next_token=2` → second page |
| `chunk_limit` | Results per page (default 10, max 100) |
| `total_results` | Total candidates in the result set (across ALL pages) |
| `total_pages` | `ceil(total_results / chunk_limit)` |

On first call (`next_token=1`): Milvus is queried and **all `candidate_k` results** are cached in Redis.  
On subsequent pages (`next_token=2,3,...`): Redis cache is hit; Milvus is NOT called again.  
Cache TTL: 1 hour (`CACHE_TTL_SECONDS=3600`).

`candidate_k` is inflated by `multiplication_factor` to pre-fetch extra candidates for future pages:
```
candidate_k = max(chunk_limit, round(chunk_limit × multiplication_factor))
if next_token > 1:
    candidate_k = max(candidate_k, chunk_limit × next_token)
```

---

### 15.7 Version Filtering Logic

Every re-ingestion of the same `source_id` gets `version` incremented (0, 1, 2, ...).  
Old vectors are **NOT deleted** from Milvus — they co-exist.

**Default behaviour** (`version=-1`, no `ingestion_id` filter): Latest version only.  
Algorithm:
1. Fetch `candidate_k × 10` results from Milvus (over-fetch)
2. Group by `base_ingestion_id` (strip `_v0_hash` suffix)
3. Find `max(version)` per group
4. Keep only hits where `version == max` for their group

**With `ingestion_id` filter**: Postgres is queried first to get `is_latest=True` version number, then Milvus is filtered with `version == N` server-side.

---

### 15.8 Similarity Score Guide

Scores observed for `mxbai-embed-large` on Method One plan content:

| Range | Interpretation |
|---|---|
| 0.85+ | Near-identical content, exact match |
| 0.75–0.85 | Highly relevant — same topic, overlapping vocabulary |
| 0.65–0.75 | Relevant — same domain, related steps |
| 0.55–0.65 | Loosely related |
| < 0.55 | Likely noise for this corpus |

The live SAP Core query returned 0.754–0.778 — all in the "highly relevant" band. This is expected: the query is a general description of the exact content stored.

---

### 15.9 How to Call the API

**Basic semantic search (page 1):**
```bash
curl -X POST http://localhost:8000/v1/retrieval \
  -H "Authorization: $(cat .token)" \
  -H "tenant-id: emtenant1" \
  -H "classification-context: method1" \
  -H "language: en" \
  -H "Content-Type: application/json" \
  -d '{
    "search_query": "What are the steps to implement SAP Core?",
    "chunk_limit": 5,
    "next_token": 1,
    "filter_criteria": {"similarity_percentage": 0}
  }'
```

**Page 2 of the same query** (Redis cache hit — no Milvus call):
```bash
# Same body, next_token=2
-d '{"search_query": "...", "chunk_limit": 5, "next_token": 2, ...}'
```

**Filtered to a specific ingestion:**
```bash
-d '{
  "search_query": "...",
  "ingestion_id": "58ec031f-3edf-463f-9016-7c0e97d50498",
  "chunk_limit": 10,
  "next_token": 1
}'
```

**With similarity threshold (only high-confidence results):**
```bash
"filter_criteria": {"similarity_percentage": 70}
```
This discards any chunk with `cosine_similarity < 0.70`.

**Method One retrieval** (triggers SA selection LLM phase):
```bash
-d '{"search_query": "...", "method_one_retrieval": true, "chunk_limit": 10, "next_token": 1}'
```

---

### 15.10 Key Source Files for Retrieval

| File | Role |
|---|---|
| `app.py` lines 547–1140 | `/v1/retrieval` route handler — orchestrates all steps |
| `services/retrieval_service.py` | Older service path (used by `search()` method); superseded by inline app.py logic |
| `core/adapters/milvus_adapter.py` | `_search_hybrid_pymilvus()` → raw Milvus pymilvus Collection.search() |
| `core/vectorstores/milvus_bm25_search.py` | `hybrid_search()` → AnnSearchRequest + RRFRanker fusion |
| `core/vectorstores/milvus_vector_adapter.py` | `search_similar_chunks()` → orchestrates adapter + version filter |
| `services/llm_rerank_service.py` | Optional LLM re-ranking of candidates |
| `services/llm_answer_service.py` | Optional LLM answer synthesis from retrieved chunks |
| `utils/query_normalizer.py` | Query normalisation + Redis cache key generation |
| `utils/retrieval_utils.py` | `resolve_collection_name()` — standard vs project-scoped collection routing |
