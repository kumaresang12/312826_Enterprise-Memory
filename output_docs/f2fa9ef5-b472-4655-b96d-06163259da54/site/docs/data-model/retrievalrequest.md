# Entity — `RetrievalRequest`

_Source: `src/reinvention_ai_enterprise_memory/models/retrieval.py:29` · Qualified name: `src/reinvention_ai_enterprise_memory/models/retrieval.py::RetrievalRequest` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_RetrievalRequest plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  RetrievalRequest {
    string search_query
    string next_token
    string ingestion_id
    string document_id
    int chunk_limit
    string source_id
    string filter_criteria
    boolean method_one_retrieval
  }
  FilterCriteria {
    float similarity_percentage
    string source_id
  }
  RetrievalRequest }o--|| FilterCriteria : filter_criteria
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `search_query` | `str` | yes | — | — | — |
| `next_token` | `int | None` | yes | — | — | — |
| `ingestion_id` | `str | list[str] | None` | yes | — | — | — |
| `document_id` | `str | None` | yes | — | — | — |
| `chunk_limit` | `int` | yes | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |
| `filter_criteria` | `FilterCriteria | None` | yes | — | — | [FilterCriteria](filtercriteria.md) (many → 1) |
| `method_one_retrieval` | `bool` | yes | — | — | — |
| `arc_retrieval` | `bool` | yes | — | — | — |
| `requested_sections` | `list[str] | None` | yes | — | — | — |
| `skip_query_optimization` | `bool` | yes | — | — | — |

## Outbound relations

- `filter_criteria` → [FilterCriteria](filtercriteria.md) (many → 1) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
