# Entity — `PresignedUrlResponse`

_Source: `src/reinvention_ai_enterprise_memory/models/ingestion.py:21` · Qualified name: `src/reinvention_ai_enterprise_memory/models/ingestion.py::PresignedUrlResponse` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_PresignedUrlResponse plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  PresignedUrlResponse {
    string presigned_url
    string url_expires_at
    int url_expires_in_seconds
    string bucket
    string object_name
    string file_size
    string content_type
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
  }
  DocumentInfo }o--|| PresignedUrlResponse : presigned_url_info
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `presigned_url` | `str` | yes | — | — | — |
| `url_expires_at` | `str` | yes | — | — | — |
| `url_expires_in_seconds` | `int` | yes | — | — | — |
| `bucket` | `str | None` | yes | — | — | — |
| `object_name` | `str | None` | yes | — | — | — |
| `file_size` | `int | None` | yes | — | — | — |
| `content_type` | `str | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [DocumentInfo](documentinfo.md) via `presigned_url_info` (many → 1) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
