# Module — `src/reinvention_ai_enterprise_memory` (LLD)

The `src/reinvention_ai_enterprise_memory` directory serves as the composition root for the entire enterprise memory service, assembling twelve internal collaborators — including `core/adapters`, `core/processors`, `core/vectorstores`, `config`, `models`, and `middleware` — plus the external `reinvention_ai_auth_shim` into a single FastAPI application (`app.py`). With a fan-out of 12 and fan-in of 1, this module sits at the top of the dependency tree, wiring multi-tenant document ingestion, retrieval-augmented generation endpoints, project initialization, and cache metrics into a unified REST surface. The public surface exports nine symbols — `app`, `startup_event`, `root`, `create_ingestion`, `get_ingestion_status`, `retrieve_documents`, `initialize_project`, `cache_metrics`, and `reset_cache_metrics` — consumed downstream only by the `tests` module, which makes this the natural orchestration boundary for integration-level validation.

Because this package depends on nearly every other module in the system yet exposes a minimal interface to its sole dependent, it exhibits the classic composition-root profile: high coupling to implementation details but a narrow contract for consumers. The two-file footprint (package init and application bootstrap) keeps side-effect initialization and route registration isolated from the domain logic distributed across the `core` hierarchy. This boundary is critical for understanding how authentication, middleware, and configuration flow into the request lifecycle without contaminating the processor and vectorstore abstractions below.

For the file-level view — including how `app.py` declares routes and orchestrates startup — consult the Codebase Guide entry for `src/reinvention_ai_enterprise_memory`.

_Domain hint: `Enterprise AI knowledge/memory platform — multi-tenant document ingestion and retrieval-augmented generation (RAG)`_

## Responsibility

Top-level package for the Reinvention AI Enterprise Memory service. Hosts the FastAPI application (`app.py`) that wires together the full enterprise memory stack — exposing REST endpoints for document ingestion, retrieval, project initialization, and cache metrics — by composing adapters from `core/adapters`, document/query pipelines from `core/processors` and `core/vectorstores`, request/response schemas from `models`, database configuration from `config`, request logging from `middleware`, and authentication from the external `reinvention_ai_auth_shim`. It also depends on sibling service, repository, and utility packages (ingestion, project, LLM answer/rerank, Redis cache, ARC pipeline, validators, event emitters, cache metrics) to orchestrate the multi-tenant memory workflow. Consumed downstream by `tests`.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 9 symbol(s) |
| Collaborators | 9 |
| Fan-in | 1 module(s) |
| Fan-out | 12 module(s) |

## Public surface

- `app`
- `startup_event`
- `root`
- `create_ingestion`
- `get_ingestion_status`
- `retrieve_documents`
- `initialize_project`
- `cache_metrics`
- `reset_cache_metrics`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_auth_shim`](./src__reinvention_ai_auth_shim.md)
- [`src/reinvention_ai_enterprise_memory/config`](./src__reinvention_ai_enterprise_memory__config.md)
- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/middleware`](./src__reinvention_ai_enterprise_memory__middleware.md)
- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/__init__.py` | Serves as the package initialization file for the reinvention_ai_enterprise_memory module. This f… | — |
| `src/reinvention_ai_enterprise_memory/app.py` | Main FastAPI application entry point for the Reinvention AI Enterprise Memory service. Provides R… | `app`, `startup_event`, `root`, … (+6) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
