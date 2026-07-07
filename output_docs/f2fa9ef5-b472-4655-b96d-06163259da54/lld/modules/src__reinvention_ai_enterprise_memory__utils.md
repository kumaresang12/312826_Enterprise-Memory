# Module — `src/reinvention_ai_enterprise_memory/utils` (LLD)

The `src/reinvention_ai_enterprise_memory/utils` module carries a broad collection of cross-cutting infrastructure utilities that support validation, observability, caching, ingestion, and retrieval workflows across the enterprise memory platform. It draws domain types from `models` and tenant/project lookups from `repositories`, yet exhibits a fan-in of seven — meaning `services`, `services/arc`, `middleware`, `core/vectorstores`, `reinvention_ai_enterprise_memory`, `reinvention_ai_auth_shim`, and `tests` all depend on it — positioning it as a foundational layer with wide coupling. The public surface of thirty-five symbols spans input validators, ZIP archive processing, query normalization, cache-key generation, three deduplication strategies (`ExactDeduplicator`, `SemanticDeduplicator`, `HybridDeduplicator`), cache metrics tracking (`CacheMetrics`, `CacheMetricsTracker`, `CacheTimer`, `get_cache_metrics_tracker`), retrieval helpers for environment parsing and collection name resolution, Method One summary/plan loading, LiteLLM team info lookup, and a comprehensive event emission API (`extract_tracking_headers`, `extract_bearer_token`, `build_event_context`, `emit_event`, `emit_ingestion_completed_event`).

This high fan-in and zero fan-out mark `utils` as a leaf module in the dependency graph — it provides capabilities but requires no downstream packages beyond `models` and `repositories`. That said, the breadth of responsibilities bundled here (validation, deduplication, caching, observability, ingestion helpers, retrieval helpers, third-party proxy lookups) suggests an opportunity to decompose into smaller, more focused modules as the codebase scales. The eleven files include `cache_metrics.py`, `deduplication.py`, `event_emitters.py`, `litellm_team_info.py`, and `method_one_summaries.py`, each addressing a distinct cross-cutting concern.

For a complete listing of files and per-file purposes within this module, see the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/utils`.

_Domain hint: `Enterprise AI memory / RAG platform — shared infrastructure utilities (validation, observability, caching, ingestion, retrieval helpers) for a multi-tenant document ingestion and retrieval system`_

## Responsibility

Provides a broad collection of cross-cutting utilities that support the enterprise memory system, including input validation (`InputValidator`, FastAPI header validators), ZIP archive ingestion, query normalization and cache-key generation, deduplication of retrieved chunks, cache performance metrics tracking, retrieval helpers (env parsing, collection name resolution), Method One summary/plan loading, LiteLLM team info lookup, and a comprehensive event emission layer for observability across ingestion, retrieval, auth, ARC, and API lifecycle events. It draws domain types from `models` and tenant/project lookups from `repositories`, and is consumed widely by `services` (including `services/arc`), `middleware`, `core/vectorstores`, the top-level `reinvention_ai_enterprise_memory` package, `reinvention_ai_auth_shim`, and `tests`.

## At a glance

| Dimension | Value |
|---|---|
| Files | 11 |
| Public surface | 35 symbol(s) |
| Collaborators | 9 |
| Fan-in | 7 module(s) |
| Fan-out | 2 module(s) |

## Public surface

- `CacheMetrics`
- `CacheMetricsTracker`
- `CacheTimer`
- `get_cache_metrics_tracker`
- `ExactDeduplicator`
- `SemanticDeduplicator`
- `HybridDeduplicator`
- `extract_tracking_headers`
- `extract_bearer_token`
- `build_event_context`
- `emit_event`
- `emit_ingestion_completed_event`
- `emit_ingestion_failed_event`
- `emit_retrieval_completed_event`
- `emit_retrieval_cache_hit_event`
- `emit_retrieval_cache_miss_event`
- `emit_api_request_received_event`
- `emit_api_response_sent_event`
- `emit_auth_token_failed_event`
- `LiteLLMTeamInfo`
- `get_sa_summaries`
- `get_sa_plan`
- `QueryNormalizer`
- `safe_int_env`
- `safe_float_env`
- `parse_metadata`
- `build_chunk_result`
- `resolve_collection_name`
- `validate_tenant_headers`
- `validate_optional_headers`
- `validate_ingestion_headers`
- `validate_retrieval_headers`
- `create_validation_context`
- `InputValidator`
- `ZipIngestion`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_auth_shim`](./src__reinvention_ai_auth_shim.md)
- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/middleware`](./src__reinvention_ai_enterprise_memory__middleware.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)
- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/utils/__init__.py` | This __init__.py file serves as the package entry point for the utils module, aggregating and re-… | — |
| `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py` | This file provides comprehensive cache performance tracking and metrics collection for the enterp… | `CacheMetrics`, `CacheMetricsTracker`, `CacheTimer`, … (+1) |
| `src/reinvention_ai_enterprise_memory/utils/deduplication.py` | This file provides deduplication utilities for removing duplicate memory chunks using exact text… | `ExactDeduplicator`, `SemanticDeduplicator`, `HybridDeduplicator` |
| `src/reinvention_ai_enterprise_memory/utils/event_emitters.py` | This file provides comprehensive event emission utilities for the enterprise memory system, enabl… | `extract_tracking_headers`, `extract_bearer_token`, `build_event_context`, … (+47) |
| `src/reinvention_ai_enterprise_memory/utils/litellm_team_info.py` | Provides a service class for retrieving LiteLLM team information from a proxy server to support t… | `LiteLLMTeamInfo` |
| `src/reinvention_ai_enterprise_memory/utils/method_one_summaries.py` | This file provides utilities for loading Method One standard approach summaries and plans from th… | `get_sa_summaries`, `get_sa_plan` |
| `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py` | Provides utility functions for normalizing query strings and generating deterministic, tenant-awa… | `QueryNormalizer` |
| `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py` | This file provides utility functions for retrieval operations, including environment variable par… | `safe_int_env`, `safe_float_env`, `parse_metadata`, … (+2) |
| `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py` | Provides FastAPI dependency functions for validating HTTP headers (tenant-specific, optional, and… | `validate_tenant_headers`, `validate_optional_headers`, `validate_ingestion_headers`, … (+2) |
| `src/reinvention_ai_enterprise_memory/utils/validator.py` | Provides centralized input validation functionality for the enterprise memory system, validating… | `InputValidator` |
| `src/reinvention_ai_enterprise_memory/utils/zip_ingestion.py` | This file handles the extraction and validation of ZIP archives uploaded for document ingestion.… | `ZipIngestion` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__utils.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
