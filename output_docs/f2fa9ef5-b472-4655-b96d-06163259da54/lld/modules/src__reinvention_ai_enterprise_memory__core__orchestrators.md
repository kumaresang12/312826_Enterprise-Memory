# Module — `src/reinvention_ai_enterprise_memory/core/orchestrators` (LLD)

The `src/reinvention_ai_enterprise_memory/core/orchestrators` module coordinates end-to-end document ingestion pipelines by composing adapters, chunkers, and processors into a coherent RAG flow. Its public surface—`IngestionOrchestrator` and `BatchIngestionOrchestrator`—wires together MinIO file storage, Kafka event messaging, Redis caching, PostgreSQL persistence, and Milvus vector storage, delegating text chunking to `core/chunkers` and content processing to `core/processors`. This composition-heavy design keeps the orchestrators themselves thin, pushing infrastructure complexity into the three downstream modules (`core/adapters`, `core/chunkers`, `core/processors`) that form its fan-out of 3.

With a fan-in of 2, the orchestrators serve as a mid-tier integration point: `core` and `services` depend on them to expose ingestion capabilities to the broader application. The `BatchIngestionOrchestrator` extends the base orchestrator to handle concurrent batch uploads with status tracking, introducing statefulness at the orchestration layer rather than in the underlying adapters. This split keeps the side-effect surface—file I/O, message emission, database writes—encapsulated in the adapters while the orchestrators manage sequencing and error handling. The three-file structure (`__init__.py`, `ingestion_orchestrator.py`, `batch_ingestion_orchestrator.py`) reflects a clear separation between single-document and batch ingestion concerns.

For the complete file inventory and per-file purpose statements, see the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/core/orchestrators`.

_Domain hint: `Enterprise document ingestion and memory/knowledge management (RAG pipeline orchestration)`_

## Responsibility

Coordinates end-to-end document ingestion pipelines for the enterprise memory system by composing storage, messaging, caching, database, and embedding adapters from `core/adapters` with text chunking from `core/chunkers` and content processors from `core/processors`. Provides both a standard `IngestionOrchestrator` (uploading files to MinIO, emitting Kafka events, caching metadata in Redis, persisting raw text to PostgreSQL, and storing embeddings in Milvus) and a `BatchIngestionOrchestrator` extension that handles concurrent batch ingestion with status tracking. Consumed by upstream `core` and `services` modules that expose ingestion capabilities to the rest of the application.

## At a glance

| Dimension | Value |
|---|---|
| Files | 3 |
| Public surface | 2 symbol(s) |
| Collaborators | 5 |
| Fan-in | 2 module(s) |
| Fan-out | 3 module(s) |

## Public surface

- `IngestionOrchestrator`
- `BatchIngestionOrchestrator`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/core/chunkers`](./src__reinvention_ai_enterprise_memory__core__chunkers.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/orchestrators/__init__.py` | This is an orchestrators package initialization file that aggregates and re-exports the ingestion… | `batch_ingestion_orchestrator`, `ingestion_orchestrator` |
| `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py` | This file provides a BatchIngestionOrchestrator that extends IngestionOrchestrator to handle conc… | `BatchIngestionOrchestrator` |
| `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py` | This file implements the IngestionOrchestrator, which coordinates the complete document ingestion… | `IngestionOrchestrator` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__orchestrators.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
