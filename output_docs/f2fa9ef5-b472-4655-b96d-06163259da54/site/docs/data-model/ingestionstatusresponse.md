# Entity — `IngestionStatusResponse`

_Source: `src/reinvention_ai_enterprise_memory/models/ingestion.py:207` · Qualified name: `src/reinvention_ai_enterprise_memory/models/ingestion.py::IngestionStatusResponse` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_IngestionStatusResponse plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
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
  IngestionStatusResponse ||--o{ DocumentInfo : documents
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `ingestion_id` | `str` | yes | — | — | — |
| `tenant_id` | `str` | no | — | — | — |
| `classification_context` | `str` | no | — | — | — |
| `language` | `str` | no | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |
| `collection_name` | `str | None` | yes | — | — | — |
| `total_documents` | `int` | yes | — | — | — |
| `completed_count` | `int` | yes | — | — | — |
| `failed_count` | `int` | yes | — | — | — |
| `pending_count` | `int` | yes | — | — | — |
| `documents` | `list[DocumentInfo]` | yes | — | — | [DocumentInfo](documentinfo.md) (1 → many) |
| `created_at` | `str` | no | — | — | — |
| `updated_at` | `str | None` | yes | — | — | — |
| `metadata` | `dict[str, Any] | None` | yes | — | — | — |

## Outbound relations

- `documents` → [DocumentInfo](documentinfo.md) (1 → many) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
