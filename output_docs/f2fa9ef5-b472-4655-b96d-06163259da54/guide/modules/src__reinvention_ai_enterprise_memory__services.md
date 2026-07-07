# Module — `src/reinvention_ai_enterprise_memory/services`

_Domain hint: `Enterprise RAG / AI knowledge-memory platform (document ingestion, vector retrieval, LLM-based answering and reranking, multi-tenant project lifecycle management)`_

> ⚠️ This module summary is **degraded** — produced without a real LLM response. Treat the responsibility line as a heuristic.

## Responsibility

This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflows for document ingestion, retrieval, ranking, project lifecycle, and caching. It composes lower-level building blocks — vectorstore and adapter clients from `core/vectorstores` and `core/adapters`, ETL/embedding logic from `core/processors`, batch/ingestion pipelines from `core/orchestrators`, persistence via `repositories`, data shapes from `models`, and shared helpers from `utils` and `config` — into higher-level services (batch and single-document ingestion, Kafka-driven async ingestion, versioning, retrieval, LLM answering and reranking, Method-One SA selection, project initialization/rollback, TTL-based purge, and Redis result caching). It is consumed by the top-level package `src/reinvention_ai_enterprise_memory` (e.g., API routers), by scheduled `jobs`, and by `tests`.

## Public surface

- `IngestionService`
- `BatchIngestionService`
- `DocumentVersionService`
- `KafkaConsumerService`
- `LLMAnswerService`
- `LLMRerankService`
- `MethodOneSASelectionService`
- `ProjectService`
- `ProjectInitRollbackError`
- `ProjectInitRuntimeRollbackError`
- `PurgeService`
- `RedisCacheService`
- `get_redis_cache_service`
- `RetrievalService`

## Collaborators

- `src/reinvention_ai_enterprise_memory/models`
- `src/reinvention_ai_enterprise_memory/repositories`
- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/core/vectorstores`
- `src/reinvention_ai_enterprise_memory/core/orchestrators`
- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory/config`
- `src/reinvention_ai_enterprise_memory/jobs`
- `src/reinvention_ai_enterprise_memory`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/services/__init__.py` | This file serves as the package initializer for the services module, providing lazy-loading funct… | `IngestionService`, `LLMAnswerService`, `LLMRerankService` |
| `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py` | This file implements a production-grade batch document ingestion service that orchestrates parall… | `BatchIngestionService` |
| `src/reinvention_ai_enterprise_memory/services/document_version_service.py` | This file provides the DocumentVersionService, which orchestrates document versioning logic for i… | `DocumentVersionService` |
| `src/reinvention_ai_enterprise_memory/services/ingestion_service.py` | This file implements the IngestionService, which orchestrates the complete document ingestion wor… | `IngestionService` |
| `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py` | This file implements a production-grade Kafka consumer service that listens for document ingestio… | `KafkaConsumerService`, `main`, `_extract_file_format` |
| `src/reinvention_ai_enterprise_memory/services/llm_answer_service.py` | (no purpose returned) | — |
| `src/reinvention_ai_enterprise_memory/services/llm_rerank_service.py` | This file provides an LLM-based reranking service that takes retrieved chunks and reorders them b… | `LLMRerankService` |
| `src/reinvention_ai_enterprise_memory/services/method_one_selection_service.py` | This file provides a service for Phase 2 LLM-based Service Advisor (SA) selection from vector sea… | `MethodOneSASelectionService` |
| `src/reinvention_ai_enterprise_memory/services/project_service.py` | This file provides a service layer for managing AI project initialization, including creating ded… | `ProjectService`, `ProjectInitRollbackError`, `ProjectInitRuntimeRollbackError` |
| `src/reinvention_ai_enterprise_memory/services/purge_service.py` | This file implements a lifecycle purge service for cleaning up expired project-init collections a… | `PurgeService` |
| `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py` | This file provides a Redis-based caching service for vector retrieval results with tenant-aware k… | `RedisCacheService`, `get_redis_cache_service` |
| `src/reinvention_ai_enterprise_memory/services/retrieval_service.py` | This file implements a retrieval service that searches for similar document chunks using vector s… | `RetrievalService` |

---

See also: [Modules index](index.md) — every module in this run.
