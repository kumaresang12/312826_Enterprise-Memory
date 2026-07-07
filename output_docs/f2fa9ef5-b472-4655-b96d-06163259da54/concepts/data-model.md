# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Data model (narrative)

The top-20 most-referenced domain entities and how they relate. Different framing from the technical [`reference/data-model.md`](../reference/data-model.md) page — that one shows every entity and every field; this one is the narrative version designed for a non-technical reader: only the entities other entities depend on, only the relations between them.

```mermaid
erDiagram
  DocumentInfo {
    str document_id
    str filename
    int file_size
  }
  ArcEntity {
    str entity_type
    str slug
    float confidence
  }
  ChunkResult {
    str chunk_id
    str chunk_text
    str file_name
  }
  Entity {
    strsolutionorasset entity_type
    str slug
    floatmaxsimilaritypercentagefrom confidence
  }
  FilterCriteria {
    float similarity_percentage
    strNone source_id
  }
  PipelineMetadata {
    str query_optimization
    strNone optimized_query
    int sub_query_count
  }
  PresignedUrlResponse {
    str presigned_url
    str url_expires_at
    int url_expires_in_seconds
  }
  BatchIngestionEntry {
    string ingestion_id
    string status
    string filename
  }
  CacheMetrics {
    int cache_hits
    int cache_misses
    float cache_hit_latency_sum
  }
  EventContext {
    Optionalstr schema_version
    Optionalstr tenant_id
    Optionalstr region
  }
  IngestionDetailResponse {
    string ingestion_id
    string status
    string filename
  }
  IngestionResponse {
    string ingestion_id
    string status
    string filename
  }
  IngestionResponse {
    str ingestion_id
    str ingestion_status
    str tenant_id
  }
  IngestionStatusResponse {
    str ingestion_id
    str tenant_id
    str classification_context
  }
  KafkaEvent {
    UUID4 event_id
    str event_type
    str event_category
  }
  PresignedUrlInfo {
    strThepresignedGETURL url
    datetimeUTCtimestampwhenURLexpir expires_at
    intSecondsuntilexpirationusefulf expires_in_seconds
  }
  ProjectErrorResponse {
    str detail
  }
  ProjectInitRequest {
    Optionalstr project_id
    str project_name
    Optionalstr description
  }
  ProjectInitResponse {
    str project_id
    str tenant_id
    str project_name
  }
  ProjectsTable {
    String project_id
    String tenant_id
    String project_name
  }
  DocumentInfo }o--|| PresignedUrlResponse : "presigned_url_info"
  IngestionResponse ||--o{ DocumentInfo : "documents"
  IngestionStatusResponse ||--o{ DocumentInfo : "documents"
```

_Top-20 narrative slice. The full diagram across every entity ships on the [technical reference page](../reference/data-model.md)._

## Top entities (by reference count)

_20 of 32 entities shown — the rest live on the technical reference page._

| Entity | Fields | References | Source |
|---|---|---|---|
| `DocumentInfo` | 13 | 2 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:58` |
| `ArcEntity` | 7 | 1 | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:8` |
| `ChunkResult` | 9 | 1 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:111` |
| `Entity` | 7 | 1 | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:29` |
| `FilterCriteria` | 2 | 1 | `src/reinvention_ai_enterprise_memory/models/retrieval.py:15` |
| `PipelineMetadata` | 10 | 1 | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:29` |
| `PresignedUrlResponse` | 7 | 1 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:21` |
| `BatchIngestionEntry` | 3 | 0 | `QATests/RIAI-698/riai698.shared.ts:35` |
| `CacheMetrics` | 9 | 0 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:22` |
| `EventContext` | 20 | 0 | `event-library/src/event_library/event_service.py:26` |
| `IngestionDetailResponse` | 5 | 0 | `QATests/RIAI-698/riai698.shared.ts:60` |
| `IngestionResponse` | 11 | 0 | `QATests/RIAI-698/riai698.shared.ts:14` |
| `IngestionResponse` | 14 | 0 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:139` |
| `IngestionStatusResponse` | 14 | 0 | `src/reinvention_ai_enterprise_memory/models/ingestion.py:207` |
| `KafkaEvent` | 25 | 0 | `event-library/src/event_library/event_service.py:59` |
| `PresignedUrlInfo` | 7 | 0 | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:23` |
| `ProjectErrorResponse` | 1 | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:62` |
| `ProjectInitRequest` | 4 | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:10` |
| `ProjectInitResponse` | 12 | 0 | `src/reinvention_ai_enterprise_memory/models/project.py:46` |
| `ProjectsTable` | 12 | 0 | `src/reinvention_ai_enterprise_memory/config/database.py:137` |
