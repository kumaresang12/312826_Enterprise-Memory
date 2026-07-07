# Module — `src/reinvention_ai_enterprise_memory/core/adapters` (LLD)

The `src/reinvention_ai_enterprise_memory/core/adapters` module serves as the infrastructure boundary for the enterprise memory system, encapsulating vendor-specific clients for Redis, Kafka, MinIO, Milvus, and PostgreSQL behind singleton adapter classes. Its public surface comprises five lazy-loading factory functions—`get_redis_adapter`, `get_kafka_producer`, `get_minio_adapter`, `get_milvus_adapter`, `get_postgres_raw_adapter`—each deferring connection initialization until first invocation, alongside the concrete adapter types themselves (`RedisAdapter`, `KafkaEventProducer`, `MinIOAdapter`, `MilvusAdapter`, `PostgresRawAdapter`). This module exhibits fan-in of 6 with zero fan-out, making it a leaf module in the dependency graph consumed by `core/orchestrators`, `core/vectorstores`, `services`, and `services/arc` without itself depending on application-layer concerns.

The adapters handle distinct infrastructure responsibilities: `KafkaEventProducer` wraps event publishing with DLQ and retry semantics, `MinIOAdapter` exposes presigned URL generation for document retrieval, and `MilvusAdapter` abstracts hybrid dense/sparse vector search operations. By isolating these vendor APIs, the module prevents coupling between domain logic and external client libraries—orchestrators and vectorstores consume the adapter interfaces rather than importing `pymilvus`, `redis-py`, or `aiokafka` directly. The six collaborators listed represent downstream consumers that inject these adapters, not upstream dependencies, reinforcing the module's role as a pure infrastructure composition point.

Refer to the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/core/adapters` to review the six adapter implementation files (`kafka_adapter.py`, `milvus_adapter.py`, `minio_adapter.py`, `postgres_raw_adapter.py`, `redis_adapter.py`) and the lazy-loading `__init__.py` that gates their instantiation.

_Domain hint: `Enterprise AI memory / RAG infrastructure integration layer`_

## Responsibility

Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton adapter classes for Redis (caching/queuing), Kafka (event publishing with DLQ and retries), MinIO (document/object storage with presigned URLs), Milvus (vector storage with hybrid dense/sparse search), and PostgreSQL (raw document and conversation persistence). Exposes lazy-loading factory functions (`get_redis_adapter`, `get_kafka_producer`, `get_minio_adapter`, `get_milvus_adapter`, `get_postgres_raw_adapter`) via its `__init__` to defer expensive client initialization. Serves as the infrastructure boundary consumed by higher-level layers including `services`, `services/arc`, `core/orchestrators`, and `core/vectorstores`, isolating them from vendor-specific client APIs.

## At a glance

| Dimension | Value |
|---|---|
| Files | 6 |
| Public surface | 11 symbol(s) |
| Collaborators | 6 |
| Fan-in | 6 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `get_redis_adapter`
- `get_kafka_producer`
- `get_minio_adapter`
- `get_milvus_adapter`
- `get_postgres_raw_adapter`
- `RedisAdapter`
- `KafkaEventProducer`
- `MinIOAdapter`
- `PresignedUrlInfo`
- `MilvusAdapter`
- `PostgresRawAdapter`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`src/reinvention_ai_enterprise_memory/core/orchestrators`](./src__reinvention_ai_enterprise_memory__core__orchestrators.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py` | This file serves as the main entry point for the adapters package, providing lazy-loading functio… | `get_redis_adapter`, `get_kafka_producer`, `get_minio_adapter`, … (+2) |
| `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py` | Provides a production-grade Kafka event adapter for publishing document ingestion events and fail… | `KafkaEventProducer` |
| `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py` | This file provides the MilvusAdapter class, a singleton adapter for managing connections, collect… | `MilvusAdapter`, `_is_project_collection` |
| `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py` | This file provides a MinIO storage adapter for document management operations. It implements a si… | `PresignedUrlInfo`, `MinIOAdapter` |
| `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py` | Provides a singleton adapter class for managing PostgreSQL database operations related to raw doc… | `PostgresRawAdapter` |
| `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py` | This file provides a singleton Redis adapter class that wraps redis-py operations for caching and… | `RedisAdapter` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__adapters.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
