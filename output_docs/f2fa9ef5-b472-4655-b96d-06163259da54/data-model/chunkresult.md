# Entity — `ChunkResult`

_Source: `src/reinvention_ai_enterprise_memory/models/retrieval.py:111` · Qualified name: `src/reinvention_ai_enterprise_memory/models/retrieval.py::ChunkResult` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_ChunkResult plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  ChunkResult {
    string chunk_id
    string chunk_text
    string file_name
    string source_id
    string topic_name
    float cosine_similarity
    float similarity_percentage
    string ingestion_id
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
  RetrievalResponse ||--o{ ChunkResult : chunks
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `chunk_id` | `str` | no | — | — | — |
| `chunk_text` | `str` | no | — | — | — |
| `file_name` | `str` | no | — | — | — |
| `source_id` | `str | None` | yes | — | — | — |
| `topic_name` | `str | None` | yes | — | — | — |
| `cosine_similarity` | `float` | no | — | — | — |
| `similarity_percentage` | `float` | no | — | — | — |
| `ingestion_id` | `str` | no | — | — | — |
| `embedding` | `list[float] | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [RetrievalResponse](retrievalresponse.md) via `chunks` (1 → many) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
