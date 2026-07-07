# Module — `src/reinvention_ai_enterprise_memory`

_Domain hint: `Enterprise AI knowledge/memory platform — multi-tenant document ingestion and retrieval-augmented generation (RAG)`_

## Responsibility

Top-level package for the Reinvention AI Enterprise Memory service. Hosts the FastAPI application (`app.py`) that wires together the full enterprise memory stack — exposing REST endpoints for document ingestion, retrieval, project initialization, and cache metrics — by composing adapters from `core/adapters`, document/query pipelines from `core/processors` and `core/vectorstores`, request/response schemas from `models`, database configuration from `config`, request logging from `middleware`, and authentication from the external `reinvention_ai_auth_shim`. It also depends on sibling service, repository, and utility packages (ingestion, project, LLM answer/rerank, Redis cache, ARC pipeline, validators, event emitters, cache metrics) to orchestrate the multi-tenant memory workflow. Consumed downstream by `tests`.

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

## Collaborators

- `src/reinvention_ai_auth_shim`
- `src/reinvention_ai_enterprise_memory/config`
- `src/reinvention_ai_enterprise_memory/core`
- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_enterprise_memory/core/vectorstores`
- `src/reinvention_ai_enterprise_memory/middleware`
- `src/reinvention_ai_enterprise_memory/models`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/__init__.py` | Serves as the package initialization file for the reinvention_ai_enterprise_memory module. This f… | — |
| `src/reinvention_ai_enterprise_memory/app.py` | Main FastAPI application entry point for the Reinvention AI Enterprise Memory service. Provides R… | `app`, `startup_event`, `root`, … (+6) |

---

See also: [Modules index](index.md) — every module in this run.
