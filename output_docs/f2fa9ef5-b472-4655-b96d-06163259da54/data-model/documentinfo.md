# Entity — `DocumentInfo`

_Source: `src/reinvention_ai_enterprise_memory/models/ingestion.py:58` · Qualified name: `src/reinvention_ai_enterprise_memory/models/ingestion.py::DocumentInfo` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_DocumentInfo plus 3 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  DocumentInfo {
    string document_id
    string filename
    int file_size
    string status
    int version
    boolean is_latest
    string source_id
    string collection_name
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
  IngestionResponse {
    string ingestion_id
    string status
    string filename
    string metadata
    float version
    string batch_info
    float total_files
    string ingestions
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
  }
  DocumentInfo }o--|| PresignedUrlResponse : presigned_url_info
  IngestionResponse ||--o{ DocumentInfo : documents
  IngestionStatusResponse ||--o{ DocumentInfo : documents
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `document_id` | `str` | yes | — | — | — |
| `filename` | `str` | yes | — | — | — |
| `file_size` | `int` | yes | — | — | — |
| `status` | `IngestionStatus` | yes | — | — | — |
| `version` | `int` | yes | — | — | — |
| `is_latest` | `bool` | yes | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |
| `collection_name` | `str | None` | yes | — | — | — |
| `minio_path` | `str | None` | yes | — | — | — |
| `kafka_published` | `bool` | yes | — | — | — |
| `chunks_count` | `int | None` | yes | — | — | — |
| `error_message` | `str | None` | yes | — | — | — |
| `presigned_url_info` | `PresignedUrlResponse | None` | yes | — | — | [PresignedUrlResponse](presignedurlresponse.md) (many → 1) |

## Outbound relations

- `presigned_url_info` → [PresignedUrlResponse](presignedurlresponse.md) (many → 1) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`

## Inbound relations

- [IngestionResponse](ingestionresponse.md) via `documents` (1 → many) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`
- [IngestionStatusResponse](ingestionstatusresponse.md) via `documents` (1 → many) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
