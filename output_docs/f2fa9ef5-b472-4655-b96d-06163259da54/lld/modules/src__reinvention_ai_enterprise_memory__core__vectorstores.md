# Module — `src/reinvention_ai_enterprise_memory/core/vectorstores` (LLD)

The `src/reinvention_ai_enterprise_memory/core/vectorstores` module establishes a pluggable abstraction layer for vector database backends, exporting a `VectorStoreAdapter` interface alongside concrete implementations for PostgreSQL (via pgvector), AWS RDS-managed PostgreSQL, and Milvus. With a fan-in of three—consumed by the root package and by `services` (including `services.arc`)—this module serves as the primary side-effect surface for embedding persistence and retrieval during both ingestion and RAG-style search flows. The `VectorStoreFactory` encapsulates strategy selection, composing lower-level clients from `core.adapters`, tenant and project entities from `repositories`, and retrieval helpers from `utils` to wire up the chosen backend at runtime.

All six symbols on the public surface (`VectorStoreFactory`, `VectorStoreAdapter`, `PostgresVectorAdapter`, `AWSManagedPostgresVectorAdapter`, `MilvusVectorAdapter`, `MilvusBM25SearchAdapter`) share responsibility for multi-tenant storage conventions—dynamic table and collection naming, ingestion metadata tracking, document versioning with `is_latest` flags—and for orchestrating similarity, hybrid, and BM25 search operations. The fan-out of three reflects the module's dependency on adapters for vendor-specific clients, on repositories for tenant context, and on utils for retrieval logic, keeping the vector store layer focused on storage semantics rather than client boilerplate. Neither the substrate nor the files show degradation, and the adapter pattern allows the system to swap backends without disrupting upstream consumers.

For the eight implementation files that back these exports—including `base_vector_store.py`, `milvus_vector_adapter.py`, and `postgres_vector_adapter.py`—consult the Codebase Guide entry for this module.

_Domain hint: `Vector database / embedding storage and retrieval for enterprise RAG memory`_

## Responsibility

Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `VectorStoreAdapter` interface and concrete implementations for PostgreSQL (with pgvector), AWS RDS-managed PostgreSQL, and Milvus backends. Handles multi-tenant embedding storage with dynamic table/collection naming, ingestion metadata tracking, document version management (is_latest flags), and similarity/hybrid/BM25 search operations. Exposes a `VectorStoreFactory` that selects the appropriate adapter by strategy name, composing lower-level clients from `core.adapters` (e.g., Milvus), tenant/project lookups from `repositories`, and helpers from `utils` (retrieval utilities). Consumed by the top-level package and by `services` (including `services.arc`) to persist and retrieve embeddings during ingestion and RAG-style search flows.

## At a glance

| Dimension | Value |
|---|---|
| Files | 8 |
| Public surface | 6 symbol(s) |
| Collaborators | 6 |
| Fan-in | 3 module(s) |
| Fan-out | 3 module(s) |

## Public surface

- `VectorStoreFactory`
- `VectorStoreAdapter`
- `PostgresVectorAdapter`
- `AWSManagedPostgresVectorAdapter`
- `MilvusVectorAdapter`
- `MilvusBM25SearchAdapter`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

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

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__vectorstores.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
