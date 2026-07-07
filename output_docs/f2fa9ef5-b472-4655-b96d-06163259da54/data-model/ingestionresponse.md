# Entity — `IngestionResponse`

_Source: `QATests/RIAI-698/riai698.shared.ts:14` · Qualified name: `QATests/RIAI-698/riai698.shared.ts::IngestionResponse` · Persistence: transient (🧱)_

**Annotations:** `typescript`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `ingestion_id` | `string` | yes | — | — | — |
| `status` | `string` | yes | — | — | — |
| `filename` | `string` | yes | — | — | — |
| `metadata` | — | yes | — | — | — |
| `version` | `number` | yes | — | — | — |
| `batch_info` | — | yes | — | — | — |
| `total_files` | `number` | yes | — | — | — |
| `ingestions` | `Array<` | yes | — | — | — |
| `ingestion_id` | `string` | no | — | — | — |
| `status` | `string` | no | — | — | — |
| `filename` | `string` | yes | — | — | — |

## Outbound relations

_No outbound relations._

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
