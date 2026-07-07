# Module — `src/reinvention_ai_enterprise_memory/core/orchestrators`

_Domain hint: `Enterprise document ingestion and memory/knowledge management (RAG pipeline orchestration)`_

## Responsibility

Coordinates end-to-end document ingestion pipelines for the enterprise memory system by composing storage, messaging, caching, database, and embedding adapters from `core/adapters` with text chunking from `core/chunkers` and content processors from `core/processors`. Provides both a standard `IngestionOrchestrator` (uploading files to MinIO, emitting Kafka events, caching metadata in Redis, persisting raw text to PostgreSQL, and storing embeddings in Milvus) and a `BatchIngestionOrchestrator` extension that handles concurrent batch ingestion with status tracking. Consumed by upstream `core` and `services` modules that expose ingestion capabilities to the rest of the application.

## Public surface

- `IngestionOrchestrator`
- `BatchIngestionOrchestrator`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/core/chunkers`
- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/core`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/orchestrators/__init__.py` | This is an orchestrators package initialization file that aggregates and re-exports the ingestion… | `batch_ingestion_orchestrator`, `ingestion_orchestrator` |
| `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py` | This file provides a BatchIngestionOrchestrator that extends IngestionOrchestrator to handle conc… | `BatchIngestionOrchestrator` |
| `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py` | This file implements the IngestionOrchestrator, which coordinates the complete document ingestion… | `IngestionOrchestrator` |

---

See also: [Modules index](index.md) — every module in this run.
