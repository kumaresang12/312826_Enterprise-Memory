# Module — `src/reinvention_ai_enterprise_memory/core/ranking`

_Domain hint: `Information retrieval / search ranking for enterprise memory`_

## Responsibility

Provides text ranking capabilities for search and retrieval within the enterprise memory system. Implements the BM25 lexical ranking algorithm for scoring document relevance to queries, and supports hybrid scoring that combines BM25 lexical scores with vector-based semantic similarity. This module appears isolated in the dependency graph, suggesting it is a self-contained ranking utility intended to be consumed by higher-level search or retrieval components.

## Public surface

- `BM25Ranker`
- `BM25HybridScore`
- `bm25_ranker`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/ranking/__init__.py` | This file serves as the package initializer for the ranking module, exposing the BM25 ranking fun… | `bm25_ranker` |
| `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py` | This file implements BM25 ranking for text search, including a BM25Ranker class that indexes docu… | `BM25Ranker`, `BM25HybridScore` |

---

See also: [Modules index](index.md) — every module in this run.
