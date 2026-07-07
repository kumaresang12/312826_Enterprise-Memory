# Entity — `FilterCriteria`

_Source: `src/reinvention_ai_enterprise_memory/models/retrieval.py:15` · Qualified name: `src/reinvention_ai_enterprise_memory/models/retrieval.py::FilterCriteria` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_FilterCriteria plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  FilterCriteria {
    float similarity_percentage
    string source_id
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
  }
  RetrievalRequest }o--|| FilterCriteria : filter_criteria
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `similarity_percentage` | `float` | yes | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [RetrievalRequest](retrievalrequest.md) via `filter_criteria` (many → 1) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
