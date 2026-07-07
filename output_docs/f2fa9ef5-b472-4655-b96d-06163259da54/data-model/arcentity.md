# Entity — `ArcEntity`

_Source: `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:8` · Qualified name: `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py::ArcEntity` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_ArcEntity plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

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
  RetrievalResponse {
    string search_query
    float total_results
    float current_page
    float chunks_per_page
    float total_pages
    string chunks
    string chunk_id
    string chunk_text
  }
  RetrievalResponse ||--o{ ArcEntity : entities
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `entity_type` | `str` | yes | — | — | — |
| `slug` | `str` | yes | — | — | — |
| `confidence` | `float` | yes | — | — | — |
| `chunk_count` | `int` | yes | — | — | — |
| `content_types` | `list[str]` | yes | — | — | — |
| `companion_data` | `dict | None` | yes | — | — | — |
| `companion_summary` | `str | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [RetrievalResponse](retrievalresponse.md) via `entities` (1 → many) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
