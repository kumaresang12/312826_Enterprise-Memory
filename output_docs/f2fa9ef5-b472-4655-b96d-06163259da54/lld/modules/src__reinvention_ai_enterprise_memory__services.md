# Module — `src/reinvention_ai_enterprise_memory/services` (LLD)

The `src/reinvocation_ai_enterprise_memory/services` module is the service layer for the enterprise memory system, sitting between application entrypoints (API routers, scheduled jobs) and a constellation of eight lower-level collaborators that handle persistence, vector retrieval, embedding, and external adapters. It exports twelve public symbols—`IngestionService`, `BatchIngestionService`, `ProjectService`, `LLMAnswerService`, `LLMRerankService`, and others—that compose orchestrators from `core/orchestrators`, processors from `core/processors`, vectorstore clients from `core/vectorstores`, and repositories into complete business workflows: single-document and batch ingestion, Kafka-driven async ingestion via `KafkaConsumerService`, document versioning, LLM-powered answering and reranking, project initialization with rollback semantics (`ProjectInitRollbackError`), TTL-based purge, and Redis caching. With fan-out of eight and fan-in of three, this module bridges the gap between infrastructure primitives and the thin API/job layer above, making it a natural seam for transaction boundaries and error handling.

The module is marked degraded (one file, `llm_answer_service.py`, lacks a purpose statement), signaling a documentation gap that may complicate onboarding; the remaining eleven files—`batch_ingestion_service.py`, `ingestion_service.py`, `kafka_consumer_service.py`, `document_version_service.py`, and others—are well-documented and production-grade. The three dependent modules (`src/reinvocation_ai_enterprise_memory`, `jobs`, `tests`) rely on this service layer to avoid reaching directly into `repositories` or `core/processors`, enforcing a clean layering discipline. For a file-by-file breakdown and inline implementation notes, consult the Codebase Guide entry for `src/reinvocation_ai_enterprise_memory/services`.

_Domain hint: `Enterprise RAG / AI knowledge-memory platform (document ingestion, vector retrieval, LLM-based answering and reranking, multi-tenant project lifecycle management)`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflows for document ingestion, retrieval, ranking, project lifecycle, and caching. It composes lower-level building blocks — vectorstore and adapter clients from `core/vectorstores` and `core/adapters`, ETL/embedding logic from `core/processors`, batch/ingestion pipelines from `core/orchestrators`, persistence via `repositories`, data shapes from `models`, and shared helpers from `utils` and `config` — into higher-level services (batch and single-document ingestion, Kafka-driven async ingestion, versioning, retrieval, LLM answering and reranking, Method-One SA selection, project initialization/rollback, TTL-based purge, and Redis result caching). It is consumed by the top-level package `src/reinvention_ai_enterprise_memory` (e.g., API routers), by scheduled `jobs`, and by `tests`.

## At a glance

| Dimension | Value |
|---|---|
| Files | 12 |
| Public surface | 14 symbol(s) |
| Collaborators | 11 |
| Fan-in | 3 module(s) |
| Fan-out | 8 module(s) |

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

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/jobs`](./src__reinvention_ai_enterprise_memory__jobs.md)
- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/config`](./src__reinvention_ai_enterprise_memory__config.md)
- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/core/orchestrators`](./src__reinvention_ai_enterprise_memory__core__orchestrators.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/services/__init__.py` | This file serves as the package initializer for the services module, providing lazy-loading funct… | `IngestionService`, `LLMAnswerService`, `LLMRerankService` |
| `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py` | This file implements a production-grade batch document ingestion service that orchestrates parall… | `BatchIngestionService` |
| `src/reinvention_ai_enterprise_memory/services/document_version_service.py` | This file provides the DocumentVersionService, which orchestrates document versioning logic for i… | `DocumentVersionService` |
| `src/reinvention_ai_enterprise_memory/services/ingestion_service.py` | This file implements the IngestionService, which orchestrates the complete document ingestion wor… | `IngestionService` |
| `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py` | This file implements a production-grade Kafka consumer service that listens for document ingestio… | `KafkaConsumerService`, `main`, `_extract_file_format` |
| `src/reinvention_ai_enterprise_memory/services/llm_answer_service.py` ⚠️ | (no purpose returned) | — |
| `src/reinvention_ai_enterprise_memory/services/llm_rerank_service.py` | This file provides an LLM-based reranking service that takes retrieved chunks and reorders them b… | `LLMRerankService` |
| `src/reinvention_ai_enterprise_memory/services/method_one_selection_service.py` | This file provides a service for Phase 2 LLM-based Service Advisor (SA) selection from vector sea… | `MethodOneSASelectionService` |
| `src/reinvention_ai_enterprise_memory/services/project_service.py` | This file provides a service layer for managing AI project initialization, including creating ded… | `ProjectService`, `ProjectInitRollbackError`, `ProjectInitRuntimeRollbackError` |
| `src/reinvention_ai_enterprise_memory/services/purge_service.py` | This file implements a lifecycle purge service for cleaning up expired project-init collections a… | `PurgeService` |
| `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py` | This file provides a Redis-based caching service for vector retrieval results with tenant-aware k… | `RedisCacheService`, `get_redis_cache_service` |
| `src/reinvention_ai_enterprise_memory/services/retrieval_service.py` | This file implements a retrieval service that searches for similar document chunks using vector s… | `RetrievalService` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__services.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
