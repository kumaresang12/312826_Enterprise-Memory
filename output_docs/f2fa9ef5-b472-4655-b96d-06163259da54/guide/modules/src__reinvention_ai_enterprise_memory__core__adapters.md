# Module — `src/reinvention_ai_enterprise_memory/core/adapters`

_Domain hint: `Enterprise AI memory / RAG infrastructure integration layer`_

## Responsibility

Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton adapter classes for Redis (caching/queuing), Kafka (event publishing with DLQ and retries), MinIO (document/object storage with presigned URLs), Milvus (vector storage with hybrid dense/sparse search), and PostgreSQL (raw document and conversation persistence). Exposes lazy-loading factory functions (`get_redis_adapter`, `get_kafka_producer`, `get_minio_adapter`, `get_milvus_adapter`, `get_postgres_raw_adapter`) via its `__init__` to defer expensive client initialization. Serves as the infrastructure boundary consumed by higher-level layers including `services`, `services/arc`, `core/orchestrators`, and `core/vectorstores`, isolating them from vendor-specific client APIs.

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

## Collaborators

- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/services/arc`
- `src/reinvention_ai_enterprise_memory/core/orchestrators`
- `src/reinvention_ai_enterprise_memory/core/vectorstores`
- `src/reinvention_ai_enterprise_memory/core`
- `src/reinvention_ai_enterprise_memory`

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

See also: [Modules index](index.md) — every module in this run.
