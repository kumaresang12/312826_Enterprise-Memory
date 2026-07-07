# Entity — `RetrievalResponse`

_Source: `QATests/RIAI-698/riai698.shared.ts:300` · Qualified name: `QATests/RIAI-698/riai698.shared.ts::RetrievalResponse` · Persistence: transient (🧱)_

**Annotations:** `typescript`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `search_query` | `string` | yes | — | — | — |
| `total_results` | `number` | yes | — | — | — |
| `current_page` | `number` | yes | — | — | — |
| `chunks_per_page` | `number` | yes | — | — | — |
| `total_pages` | `number` | yes | — | — | — |
| `chunks` | `Array<` | yes | — | — | — |
| `chunk_id` | `string` | yes | — | — | — |
| `chunk_text` | `string` | yes | — | — | — |
| `file_name` | `string` | yes | — | — | — |
| `cosine_similarity` | `number` | yes | — | — | — |
| `ingestion_id` | `string` | yes | — | — | — |
| `metadata` | `Record<string, unknown>` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

## Used by routes

API endpoints whose request or response schema references this entity (detected from `RouteDetail.request_body.ref_entity` / `RouteResponse.ref_entity`).

| Method | Path | Where | Source |
|---|---|---|---|
| `POST` | [/v1/retrieval](../api-reference/routes/post__v1_retrieval.md) | response 200 | `src/reinvention_ai_enterprise_memory/app.py:858` |

---

See also: [Data model index](index.md) — full ER diagram and entities table.
