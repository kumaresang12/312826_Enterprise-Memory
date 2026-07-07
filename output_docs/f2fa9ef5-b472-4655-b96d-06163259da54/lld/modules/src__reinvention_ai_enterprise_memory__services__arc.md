# Module — `src/reinvention_ai_enterprise_memory/services/arc` (LLD)

The `src/reinvention_ai_enterprise_memory/services/arc` module carries responsibility for the ARC (Augmented Retrieval with Companions) pipeline, which enriches hybrid vector and BM25 search results with contextual entity metadata through a multi-stage orchestration. With a fan-out of 5, it composes `core/processors` for LLM-driven query optimization and entity selection, `core/adapters` and `core/vectorstores` for Milvus hybrid retrieval, `models` for typed result containers like `Entity` and `SelectionResult`, and `utils` for shared retrieval primitives. Its fan-in of 1 indicates tight coupling to the top-level `src/reinvention_ai_enterprise_memory` package, which consumes it as the sole composition root for context-enriched retrieval.

The public surface exposes ten symbols anchored by `run_arc_pipeline`, the orchestrator that threads together `optimize_query` (sub-query rewriting), `identify_entities` and `select_entities_llm` (entity identification and ranking), `load_companion` (JSON companion data fetching), `enforce_budget` (token-window trimming), and `build_companion_summary` (filtered section assembly). The `RelevanceClassifierService` guards the pipeline entry with a learned relevance gate. This surface is consumed exclusively by the parent package, making the module a single-purpose service layer rather than a shared utility — changes here propagate directly to the system's primary retrieval path.

The module comprises seven files, including `pipeline.py` (the orchestrator), `query_optimizer.py`, `entity_selector.py`, `companion_loader.py`, and `prompts.py` for LLM prompt templates. For the complete file inventory and per-file responsibilities, see the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/services/arc`.

_Domain hint: `Enterprise AI memory / retrieval-augmented generation (RAG) with entity-aware context enrichment`_

## Responsibility

Implements the ARC (Augmented Retrieval with Companions) service pipeline that enriches vector/BM25 search results with contextual entity metadata. It orchestrates a multi-stage flow — query relevance classification, LLM-based query optimization into sub-queries, hybrid chunk retrieval, entity (solution/asset) identification and ranking, companion JSON loading with section filtering, and token-budget enforcement — by composing LLM `processors` for reasoning, `vectorstores`/`adapters` (Milvus BM25) for retrieval, `models.arc_retrieval` for typed results, and `utils.retrieval_utils` for shared helpers. Consumed by the top-level `reinvention_ai_enterprise_memory` package as the primary retrieval enrichment service.

## At a glance

| Dimension | Value |
|---|---|
| Files | 7 |
| Public surface | 10 symbol(s) |
| Collaborators | 6 |
| Fan-in | 1 module(s) |
| Fan-out | 5 module(s) |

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

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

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

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__services__arc.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
