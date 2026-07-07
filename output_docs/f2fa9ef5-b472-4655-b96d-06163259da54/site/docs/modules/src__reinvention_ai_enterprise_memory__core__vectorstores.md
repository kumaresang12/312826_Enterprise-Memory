# Module — `src/reinvention_ai_enterprise_memory/core/vectorstores`

_Domain hint: `Vector database / embedding storage and retrieval for enterprise RAG memory`_

## Responsibility

Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `VectorStoreAdapter` interface and concrete implementations for PostgreSQL (with pgvector), AWS RDS-managed PostgreSQL, and Milvus backends. Handles multi-tenant embedding storage with dynamic table/collection naming, ingestion metadata tracking, document version management (is_latest flags), and similarity/hybrid/BM25 search operations. Exposes a `VectorStoreFactory` that selects the appropriate adapter by strategy name, composing lower-level clients from `core.adapters` (e.g., Milvus), tenant/project lookups from `repositories`, and helpers from `utils` (retrieval utilities). Consumed by the top-level package and by `services` (including `services.arc`) to persist and retrieve embeddings during ingestion and RAG-style search flows.

## Public surface

- `VectorStoreFactory`
- `VectorStoreAdapter`
- `PostgresVectorAdapter`
- `AWSManagedPostgresVectorAdapter`
- `MilvusVectorAdapter`
- `MilvusBM25SearchAdapter`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/repositories`
- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/services/arc`
- `src/reinvention_ai_enterprise_memory`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/vectorstores/__init__.py` | This file serves as the package entry point for the vectorstores module, consolidating imports fr… | `aws_managed_postgres_vector_adapter`, `base_vector_store`, `milvus_vector_adapter`, … (+2) |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py` | This file provides an adapter class for AWS RDS PostgreSQL with pgvector extension support, manag… | `AWSManagedPostgresVectorAdapter` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/base_vector_store.py` | Defines the abstract base class VectorStoreAdapter that establishes the interface contract for ve… | `VectorStoreAdapter` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py` | Provides a search adapter for Milvus vector database that implements BM25 sparse search, dense ve… | `MilvusBM25SearchAdapter` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py` | This file implements a Milvus-based vector store adapter for storing, searching, and managing doc… | `MilvusVectorAdapter` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py` | This file provides a PostgreSQL-based vector store adapter that implements storage and retrieval… | `PostgresVectorAdapter` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py` | This file implements a factory pattern for creating vector store adapters. It provides a central… | `VectorStoreFactory` |
| `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py` | Implements a factory pattern for creating vector store adapter instances. Provides a registry of… | `VectorStoreFactory` |

---

See also: [Modules index](index.md) — every module in this run.
