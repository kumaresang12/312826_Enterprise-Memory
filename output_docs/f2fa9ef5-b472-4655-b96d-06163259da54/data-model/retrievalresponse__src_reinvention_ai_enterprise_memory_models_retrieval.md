# Entity — `RetrievalResponse`

_Source: `src/reinvention_ai_enterprise_memory/models/retrieval.py:137` · Qualified name: `src/reinvention_ai_enterprise_memory/models/retrieval.py::RetrievalResponse` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_RetrievalResponse plus 3 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  RetrievalResponse {
    string search_query
    int total_results
    string chunks
    string metadata
    string llm_response
    string selected_sa
    string sa_plan
    string entities
  }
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
  ArcEntity {
    string entity_type
    string slug
    float confidence
    int chunk_count
    string content_types
    string companion_data
    string companion_summary
  }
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
  RetrievalResponse ||--o{ ChunkResult : chunks
  RetrievalResponse ||--o{ ArcEntity : entities
  RetrievalResponse }o--|| PipelineMetadata : pipeline_metadata
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `search_query` | `str` | no | — | — | — |
| `total_results` | `int` | no | — | — | — |
| `chunks` | `list[ChunkResult]` | no | — | — | [ChunkResult](chunkresult.md) (1 → many) |
| `metadata` | `dict[str, Any]` | yes | — | — | — |
| `llm_response` | `str | None` | yes | — | — | — |
| `selected_sa` | `str | None` | yes | — | — | — |
| `sa_plan` | `list[dict[str, Any]]` | yes | — | — | — |
| `entities` | `list[ArcEntity] | None` | yes | — | — | [ArcEntity](arcentity.md) (1 → many) |
| `pipeline_metadata` | `PipelineMetadata | None` | yes | — | — | [PipelineMetadata](pipelinemetadata.md) (many → 1) |
| `warnings` | `list[str] | None` | yes | — | — | — |

## Outbound relations

- `chunks` → [ChunkResult](chunkresult.md) (1 → many) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`
- `entities` → [ArcEntity](arcentity.md) (1 → many) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`
- `pipeline_metadata` → [PipelineMetadata](pipelinemetadata.md) (many → 1) — `src/reinvention_ai_enterprise_memory/models/retrieval.py`

## Inbound relations

_No other entity in this codebase references this entity._

## Used by routes

API endpoints whose request or response schema references this entity (detected from `RouteDetail.request_body.ref_entity` / `RouteResponse.ref_entity`).

| Method | Path | Where | Source |
|---|---|---|---|
| `POST` | [/v1/retrieval](../api-reference/routes/post__v1_retrieval.md) | response 200 | `src/reinvention_ai_enterprise_memory/app.py:858` |

---

See also: [Data model index](index.md) — full ER diagram and entities table.
