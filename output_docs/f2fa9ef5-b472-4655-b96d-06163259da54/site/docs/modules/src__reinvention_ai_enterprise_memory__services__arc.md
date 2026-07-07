# Module — `src/reinvention_ai_enterprise_memory/services/arc`

_Domain hint: `Enterprise AI memory / retrieval-augmented generation (RAG) with entity-aware context enrichment`_

## Responsibility

Implements the ARC (Augmented Retrieval with Companions) service pipeline that enriches vector/BM25 search results with contextual entity metadata. It orchestrates a multi-stage flow — query relevance classification, LLM-based query optimization into sub-queries, hybrid chunk retrieval, entity (solution/asset) identification and ranking, companion JSON loading with section filtering, and token-budget enforcement — by composing LLM `processors` for reasoning, `vectorstores`/`adapters` (Milvus BM25) for retrieval, `models.arc_retrieval` for typed results, and `utils.retrieval_utils` for shared helpers. Consumed by the top-level `reinvention_ai_enterprise_memory` package as the primary retrieval enrichment service.

## Public surface

- `run_arc_pipeline`
- `optimize_query`
- `identify_entities`
- `select_entities_llm`
- `Entity`
- `SelectionResult`
- `load_companion`
- `enforce_budget`
- `build_companion_summary`
- `RelevanceClassifierService`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/core/vectorstores`
- `src/reinvention_ai_enterprise_memory/models`
- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/services/arc/__init__.py` | This file serves as the package initializer for the ARC (Adaptive Retrieval Context) service modu… | — |
| `src/reinvention_ai_enterprise_memory/services/arc/companion_loader.py` | This file provides functionality to load, filter, and manage companion data for ARC entities (sol… | `load_companion`, `enforce_budget`, `build_companion_summary` |
| `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py` | Implements entity selection logic for the ARC service, identifying and ranking solutions/assets f… | `Entity`, `SelectionResult`, `identify_entities`, … (+1) |
| `src/reinvention_ai_enterprise_memory/services/arc/pipeline.py` | Implements the ARC (Augmented Retrieval with Companions) pipeline that orchestrates query optimiz… | `run_arc_pipeline`, `_retrieve_chunks`, `_search_single`, … (+1) |
| `src/reinvention_ai_enterprise_memory/services/arc/prompts.py` | This file defines prompts for the ARC (Abstraction and Reasoning Corpus) service. It appears to b… | — |
| `src/reinvention_ai_enterprise_memory/services/arc/query_optimizer.py` | This file provides query optimization functionality for the ARC service by rewriting user queries… | `optimize_query` |
| `src/reinvention_ai_enterprise_memory/services/arc/relevance_classifier_service.py` | This file provides a service that classifies user queries as RELEVANT or NOT_RELEVANT for ARC (Au… | `RelevanceClassifierService` |

---

See also: [Modules index](index.md) — every module in this run.
