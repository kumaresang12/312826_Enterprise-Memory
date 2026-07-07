# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Data Model

32 entities (2 persisted, 28 transient, 2 unknown) across 9 module(s); 10 typed relations across all entities.

Each row links to a per-entity page with a focused ER diagram, a fields table, inbound/outbound relations, and the API routes that reference the entity in their request or response schemas.

## Global ER diagram

Entities with typed fields. Edges derived from ORM relations (SQLAlchemy `relationship`, Django `ForeignKey/OneToOne/ManyToMany`, TypeORM `@ManyToOne/@OneToMany/...`) plus type-annotation inference; fallback to `*_id` naming convention for plain columns.

```mermaid
erDiagram
  ArcEntity {
    string entity_type
    string slug
    float confidence
    int chunk_count
    string content_types
    string companion_data
    string companion_summary
  }
  ChunkResult {
    string chunk_id
    string chunk_text
    string file_name
    string source_id
    string topic_name
    float cosine_similarity
    float similarity_percentage
    string ingestion_id
    string embedding
  }
  DocumentInfo {
    string document_id
    string filename
    int file_size
    string status
    int version
    boolean is_latest
    string source_id
    string collection_name
    string minio_path
    boolean kafka_published
    string chunks_count
    string error_message
    string presigned_url_info
  }
  Entity {
    string entity_type
    string slug
    string confidence
    int chunk_count
    string content_types
    string companion_data
    string companion_summary
  }
  FilterCriteria {
    float similarity_percentage
    string source_id
  }
  IngestionResponse {
    string ingestion_id
    string status
    string filename
    string metadata
    float version
    string batch_info
    float total_files
    string ingestions
    string ingestion_id
    string status
    string filename
  }
  IngestionResponse {
    string ingestion_id
    string ingestion_status
    string tenant_id
    string classification_context
    string language
    string source_id
    string collection_name
    int total_documents
    int successful_uploads
    int failed_uploads
    string documents
    string created_at
    string message
    string metadata
  }
  IngestionStatusResponse {
    string ingestion_id
    string tenant_id
    string classification_context
    string language
    string source_id
    string collection_name
    int total_documents
    int completed_count
    int failed_count
    int pending_count
    string documents
    string created_at
    string updated_at
    string metadata
  }
  PipelineMetadata {
    string query_optimization
    string optimized_query
    int sub_query_count
    string entity_selection
    string selected_sections
    int total_candidates
    int companion_budget_chars
    int companion_budget_limit
    float latency_ms
    string step_latencies_ms
  }
  PresignedUrlResponse {
    string presigned_url
    string url_expires_at
    int url_expires_in_seconds
    string bucket
    string object_name
    string file_size
    string content_type
  }
  RetrievalRequest {
    string search_query
    string next_token
    string ingestion_id
    string document_id
    int chunk_limit
    string source_id
    string filter_criteria
    boolean method_one_retrieval
    boolean arc_retrieval
    string requested_sections
    boolean skip_query_optimization
  }
  RetrievalResponse {
    string search_query
    float total_results
    float current_page
    float chunks_per_page
    float total_pages
    string chunks
    string chunk_id
    string chunk_text
    string file_name
    float cosine_similarity
    string ingestion_id
    string metadata
  }
  RetrievalResponse {
    string search_query
    int total_results
    string chunks
    string metadata
    string llm_response
    string selected_sa
    string sa_plan
    string entities
    string pipeline_metadata
    string warnings
  }
  SelectionResult {
    string entities
    string chunks
    string metadata
  }
  DocumentInfo }o--|| PresignedUrlResponse : presigned_url_info
  IngestionResponse ||--o{ DocumentInfo : documents
  IngestionStatusResponse ||--o{ DocumentInfo : documents
  RetrievalRequest }o--|| FilterCriteria : filter_criteria
  RetrievalResponse ||--o{ ChunkResult : chunks
  RetrievalResponse ||--o{ ArcEntity : entities
  RetrievalResponse }o--|| PipelineMetadata : pipeline_metadata
  SelectionResult ||--o{ Entity : entities
```

## QATests/RIAI-698

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [BatchIngestionEntry](../data-model/batchingestionentry.md) | 🧱 no | `ingestion_id`, `status`, `filename` | 0 | `QATests/RIAI-698/riai698.shared.ts:35` |
| [IngestionDetailResponse](../data-model/ingestiondetailresponse.md) | 🧱 no | `ingestion_id`, `status`, `filename`, `metadata`, `version` | 0 | `QATests/RIAI-698/riai698.shared.ts:60` |
| [IngestionResponse](../data-model/ingestionresponse.md) | 🧱 no | `ingestion_id`, `status`, `filename`, `metadata`, `version`, `batch_info`, … (5 more) | 0 | `QATests/RIAI-698/riai698.shared.ts:14` |
| [RetrievalResponse](../data-model/retrievalresponse.md) | 🧱 no | `search_query`, `total_results`, `current_page`, `chunks_per_page`, `total_pages`, `chunks`, … (6 more) | 0 | `QATests/RIAI-698/riai698.shared.ts:300` |
| [SourceMetadataVerificationResponse](../data-model/sourcemetadataverificationresponse.md) | 🧱 no | `ingestion_id`, `source_id`, `persisted` | 0 | `QATests/RIAI-698/riai698.shared.ts:52` |
| [TablePersistenceVerificationResponse](../data-model/tablepersistenceverificationresponse.md) | 🧱 no | `ingestion_id`, `table_name`, `persisted`, `status` | 0 | `QATests/RIAI-698/riai698.shared.ts:43` |

## event-library/src/event_library

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [EventContext](../data-model/eventcontext.md) | 🧱 no | `schema_version`, `tenant_id`, `region`, `trace_id`, `user_id`, `run_id`, … (14 more) | 0 | `event-library/src/event_library/event_service.py:26` |
| [KafkaEvent](../data-model/kafkaevent.md) | 🧱 no | `event_id`, `event_type`, `event_category`, `sub_topic`, `event_time`, `schema_version`, … (19 more) | 1 | `event-library/src/event_library/event_service.py:59` |
| [Settings](../data-model/settings.md) | ? | `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC_PREFIX` | 0 | `event-library/src/event_library/config.py:5` |

## src/reinvention_ai_auth_shim

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [TokenClaims](../data-model/tokenclaims.md) | 🧱 no | `realm_id`, `user_id`, `raw` | 0 | `src/reinvention_ai_auth_shim/models.py:4` |

## src/reinvention_ai_enterprise_memory/config

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [ProjectsTable](../data-model/projectstable.md) | 📦 yes | `project_id`, `tenant_id`, `project_name`, `description`, `classification_context`, `language`, … (6 more) | 0 | `src/reinvention_ai_enterprise_memory/config/database.py:137` |
| [PurgeSettings](../data-model/purgesettings.md) | 🧱 no | `enabled`, `dry_run`, `timezone_name`, `project_init_ttl_days`, `rag_latest_ttl_days`, `rag_non_latest_ttl_days`, … (2 more) | 0 | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:64` |
| [TenantConfigTable](../data-model/tenantconfigtable.md) | 📦 yes | `tenant_id`, `classification_context`, `tenant_name`, `region`, `model_name`, `embedding_model_id`, … (33 more) | 0 | `src/reinvention_ai_enterprise_memory/config/database.py:72` |

## src/reinvention_ai_enterprise_memory/core/adapters

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [PresignedUrlInfo](../data-model/presignedurlinfo.md) | 🧱 no | `url`, `expires_at`, `expires_in_seconds`, `bucket`, `object_name`, `file_size`, … (1 more) | 0 | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:23` |

## src/reinvention_ai_enterprise_memory/middleware

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [RequestResponseLoggingMiddleware](../data-model/requestresponseloggingmiddleware.md) | ? | `MAX_LOGGABLE_BODY_BYTES`, `TEXT_CONTENT_TYPES` | 0 | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:32` |

## src/reinvention_ai_enterprise_memory/models

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [ArcEntity](../data-model/arcentity.md) | 🧱 no | `entity_type`, `slug`, `confidence`, `chunk_count`, `content_types`, `companion_data`, … (1 more) | 0 | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:8` |
| [ChunkResult](../data-model/chunkresult.md) | 🧱 no | `chunk_id`, `chunk_text`, `file_name`, `source_id`, `topic_name`, `cosine_similarity`, … (3 more) | 0 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:111` |
| [DocumentInfo](../data-model/documentinfo.md) | 🧱 no | `document_id`, `filename`, `file_size`, `status`, `version`, `is_latest`, … (7 more) | 2 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:58` |
| [FilterCriteria](../data-model/filtercriteria.md) | 🧱 no | `similarity_percentage`, `source_id` | 0 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:15` |
| [IngestionResponse](../data-model/ingestionresponse__src_reinvention_ai_enterprise_memory_models_ingestion.md) | 🧱 no | `ingestion_id`, `ingestion_status`, `tenant_id`, `classification_context`, `language`, `source_id`, … (8 more) | 1 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:139` |
| [IngestionStatusResponse](../data-model/ingestionstatusresponse.md) | 🧱 no | `ingestion_id`, `tenant_id`, `classification_context`, `language`, `source_id`, `collection_name`, … (8 more) | 1 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:207` |
| [PipelineMetadata](../data-model/pipelinemetadata.md) | 🧱 no | `query_optimization`, `optimized_query`, `sub_query_count`, `entity_selection`, `selected_sections`, `total_candidates`, … (4 more) | 0 | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:29` |
| [PresignedUrlResponse](../data-model/presignedurlresponse.md) | 🧱 no | `presigned_url`, `url_expires_at`, `url_expires_in_seconds`, `bucket`, `object_name`, `file_size`, … (1 more) | 0 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:21` |
| [ProjectErrorResponse](../data-model/projecterrorresponse.md) | 🧱 no | `detail` | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:62` |
| [ProjectInitRequest](../data-model/projectinitrequest.md) | 🧱 no | `project_id`, `project_name`, `description`, `embedding_dimension` | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:10` |
| [ProjectInitResponse](../data-model/projectinitresponse.md) | 🧱 no | `project_id`, `tenant_id`, `project_name`, `description`, `classification_context`, `language`, … (6 more) | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:46` |
| [RetrievalRequest](../data-model/retrievalrequest.md) | 🧱 no | `search_query`, `next_token`, `ingestion_id`, `document_id`, `chunk_limit`, `source_id`, … (5 more) | 1 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:29` |
| [RetrievalResponse](../data-model/retrievalresponse__src_reinvention_ai_enterprise_memory_models_retrieval.md) | 🧱 no | `search_query`, `total_results`, `chunks`, `metadata`, `llm_response`, `selected_sa`, … (4 more) | 3 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:137` |
| [TenantConfig](../data-model/tenantconfig.md) | 🧱 no | `tenant_id`, `classification_context`, `tenant_name`, `region`, `model_name`, `embedding_model_id`, … (31 more) | 0 | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:9` |

## src/reinvention_ai_enterprise_memory/services/arc

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [Entity](../data-model/entity.md) | 🧱 no | `entity_type`, `slug`, `confidence`, `chunk_count`, `content_types`, `companion_data`, … (1 more) | 0 | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:29` |
| [SelectionResult](../data-model/selectionresult.md) | 🧱 no | `entities`, `chunks`, `metadata` | 1 | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:42` |

## src/reinvention_ai_enterprise_memory/utils

| Entity | Persisted | Fields (first few) | Relations | Source |
|---|---|---|---|---|
| [CacheMetrics](../data-model/cachemetrics.md) | 🧱 no | `cache_hits`, `cache_misses`, `cache_hit_latency_sum`, `cache_miss_latency_sum`, `retrieval_latency_sum`, `cache_set_operations`, … (3 more) | 0 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:22` |
