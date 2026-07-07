# Module — `src/reinvention_ai_enterprise_memory/models` (LLD)

The `src/reinvention_ai_enterprise_memory/models` directory serves as the schema layer for the enterprise memory system, exporting fifteen Pydantic models and enums that standardize contracts across document ingestion, project initialization, retrieval queries, and ARC pipeline results. With a fan-in of seven and zero fan-out, this module is a leaf in the dependency graph—no outbound collaborators—making it the foundational data-structure layer consumed by `services`, `services/arc`, `repositories`, `utils`, the top-level package, `dev_setup`, and `tests`. The public surface includes `IngestionStatus`, `IngestionResponse`, `ProjectInitRequest`, `RetrievalRequest`, `FilterCriteria`, and `ChunkResult`, each mapping to distinct request/response cycles in the API and internal pipelines.

The module's zero-dependency posture isolates schema evolution from business logic, but the degraded file count of one (out of six total) signals an incomplete or poorly-documented schema definition in `tenant_config.py` that may complicate onboarding. The broad fan-in—seven dependents—means changes to exported symbols like `calculate_batch_status` or `PresignedUrlResponse` ripple widely, demanding disciplined backward-compatibility practices. The module's role as the single source of truth for request/response shapes across the codebase positions it as the natural first stop for engineers tracing data flow from API endpoints to storage.

For the enumeration of files and per-file responsibilities inside `models`, consult the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/models`.

_Domain hint: `Enterprise knowledge/memory management — schema layer for multi-tenant document ingestion, retrieval, and project management`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory system, covering document ingestion status/responses, project initialization requests/responses, retrieval queries with filter criteria and chunk results, ARC (Agentic Retrieval and Contextualization) pipeline entities and metadata, and tenant configuration. As a foundational schema module with no outbound dependencies, it is consumed broadly across the codebase by `services` (including `services/arc`), `repositories`, `utils`, the top-level `reinvention_ai_enterprise_memory` package, `dev_setup`, and `tests` to standardize request/response contracts and internal data structures.

## At a glance

| Dimension | Value |
|---|---|
| Files | 6 |
| Public surface | 15 symbol(s) |
| Collaborators | 7 |
| Fan-in | 7 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `IngestionStatus`
- `PresignedUrlResponse`
- `DocumentInfo`
- `IngestionResponse`
- `IngestionStatusResponse`
- `calculate_batch_status`
- `ProjectInitRequest`
- `ProjectInitResponse`
- `ProjectErrorResponse`
- `FilterCriteria`
- `RetrievalRequest`
- `ChunkResult`
- `RetrievalResponse`
- `ArcEntity`
- `PipelineMetadata`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`dev_setup`](./dev_setup.md)
- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)
- [`tests`](./tests.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/models/__init__.py` | This file serves as the package initializer for the models module, consolidating imports from sub… | — |
| `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py` | Defines Pydantic data models for representing the results of ARC (Agentic Retrieval and Contextua… | `ArcEntity`, `PipelineMetadata` |
| `src/reinvention_ai_enterprise_memory/models/ingestion.py` | Defines Pydantic models and enums for document ingestion operations, including status tracking, p… | `IngestionStatus`, `PresignedUrlResponse`, `DocumentInfo`, … (+3) |
| `src/reinvention_ai_enterprise_memory/models/project.py` | Defines Pydantic models for project-related API requests and responses, including project initial… | `ProjectInitRequest`, `ProjectInitResponse`, `ProjectErrorResponse` |
| `src/reinvention_ai_enterprise_memory/models/retrieval.py` | This file defines Pydantic models for document retrieval requests and responses, including filter… | `FilterCriteria`, `RetrievalRequest`, `ChunkResult`, … (+1) |
| `src/reinvention_ai_enterprise_memory/models/tenant_config.py` ⚠️ | (no purpose returned) | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__models.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
