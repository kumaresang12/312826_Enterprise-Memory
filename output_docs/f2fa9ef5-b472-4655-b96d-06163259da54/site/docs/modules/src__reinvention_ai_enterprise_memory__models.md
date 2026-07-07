# Module — `src/reinvention_ai_enterprise_memory/models`

_Domain hint: `Enterprise knowledge/memory management — schema layer for multi-tenant document ingestion, retrieval, and project management`_

> ⚠️ This module summary is **degraded** — produced without a real LLM response. Treat the responsibility line as a heuristic.

## Responsibility

Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory system, covering document ingestion status/responses, project initialization requests/responses, retrieval queries with filter criteria and chunk results, ARC (Agentic Retrieval and Contextualization) pipeline entities and metadata, and tenant configuration. As a foundational schema module with no outbound dependencies, it is consumed broadly across the codebase by `services` (including `services/arc`), `repositories`, `utils`, the top-level `reinvention_ai_enterprise_memory` package, `dev_setup`, and `tests` to standardize request/response contracts and internal data structures.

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

## Collaborators

- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/services/arc`
- `src/reinvention_ai_enterprise_memory/repositories`
- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory`
- `dev_setup`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/models/__init__.py` | This file serves as the package initializer for the models module, consolidating imports from sub… | — |
| `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py` | Defines Pydantic data models for representing the results of ARC (Agentic Retrieval and Contextua… | `ArcEntity`, `PipelineMetadata` |
| `src/reinvention_ai_enterprise_memory/models/ingestion.py` | Defines Pydantic models and enums for document ingestion operations, including status tracking, p… | `IngestionStatus`, `PresignedUrlResponse`, `DocumentInfo`, … (+3) |
| `src/reinvention_ai_enterprise_memory/models/project.py` | Defines Pydantic models for project-related API requests and responses, including project initial… | `ProjectInitRequest`, `ProjectInitResponse`, `ProjectErrorResponse` |
| `src/reinvention_ai_enterprise_memory/models/retrieval.py` | This file defines Pydantic models for document retrieval requests and responses, including filter… | `FilterCriteria`, `RetrievalRequest`, `ChunkResult`, … (+1) |
| `src/reinvention_ai_enterprise_memory/models/tenant_config.py` | (no purpose returned) | — |

---

See also: [Modules index](index.md) — every module in this run.
