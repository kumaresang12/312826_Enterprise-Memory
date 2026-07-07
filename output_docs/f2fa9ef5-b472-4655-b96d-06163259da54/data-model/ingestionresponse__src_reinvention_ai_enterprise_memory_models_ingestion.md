# Entity — `IngestionResponse`

_Source: `src/reinvention_ai_enterprise_memory/models/ingestion.py:139` · Qualified name: `src/reinvention_ai_enterprise_memory/models/ingestion.py::IngestionResponse` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_IngestionResponse plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  IngestionResponse {
    string ingestion_id
    string ingestion_status
    string tenant_id
    string classification_context
    string language
    string source_id
    string collection_name
    int total_documents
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
  IngestionResponse ||--o{ DocumentInfo : documents
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `ingestion_id` | `str` | yes | — | — | — |
| `ingestion_status` | `str` | yes | — | — | — |
| `tenant_id` | `str` | yes | — | — | — |
| `classification_context` | `str` | yes | — | — | — |
| `language` | `str` | yes | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |
| `collection_name` | `str | None` | yes | — | — | — |
| `total_documents` | `int` | yes | — | — | — |
| `successful_uploads` | `int` | yes | — | — | — |
| `failed_uploads` | `int` | yes | — | — | — |
| `documents` | `list[DocumentInfo]` | yes | — | — | [DocumentInfo](documentinfo.md) (1 → many) |
| `created_at` | `str` | yes | — | — | — |
| `message` | `str` | yes | — | — | — |
| `metadata` | `dict[str, Any] | None` | yes | — | — | — |

## Outbound relations

- `documents` → [DocumentInfo](documentinfo.md) (1 → many) — `src/reinvention_ai_enterprise_memory/models/ingestion.py`

## Inbound relations

_No other entity in this codebase references this entity._

## Used by routes

API endpoints whose request or response schema references this entity (detected from `RouteDetail.request_body.ref_entity` / `RouteResponse.ref_entity`).

| Method | Path | Where | Source |
|---|---|---|---|
| `POST` | [/v1/ingestions](../api-reference/routes/post__v1_ingestions.md) | response 200 | `src/reinvention_ai_enterprise_memory/app.py:291` |
| `GET` | [/v1/ingestions/{ingestion_id}](../api-reference/routes/get__v1_ingestions_ingestion_id.md) | response 200 | `src/reinvention_ai_enterprise_memory/app.py:783` |

---

See also: [Data model index](index.md) — full ER diagram and entities table.
