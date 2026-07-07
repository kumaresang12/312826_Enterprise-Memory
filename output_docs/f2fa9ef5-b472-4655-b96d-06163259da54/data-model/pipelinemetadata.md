# Entity — `PipelineMetadata`

_Source: `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:29` · Qualified name: `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py::PipelineMetadata` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_PipelineMetadata plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  PipelineMetadata {
    string query_optimization
    string optimized_query
    int sub_query_count
    string entity_selection
    string selected_sections
    int total_candidates
    int companion_budget_chars
    int companion_budget_limit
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
  RetrievalResponse }o--|| PipelineMetadata : pipeline_metadata
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `query_optimization` | `str` | yes | — | — | — |
| `optimized_query` | `str | None` | yes | — | — | — |
| `sub_query_count` | `int` | yes | — | — | — |
| `entity_selection` | `str` | yes | — | — | — |
| `selected_sections` | `list[str] | None` | yes | — | — | — |
| `total_candidates` | `int` | yes | — | — | — |
| `companion_budget_chars` | `int` | yes | — | — | — |
| `companion_budget_limit` | `int` | yes | — | — | — |
| `latency_ms` | `float` | yes | — | — | — |
| `step_latencies_ms` | `dict[str, float] | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [RetrievalResponse](retrievalresponse.md) via `pipeline_metadata` (many → 1) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
