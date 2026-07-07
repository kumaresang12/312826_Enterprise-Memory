# Entity — `ProjectsTable`

_Source: `src/reinvention_ai_enterprise_memory/config/database.py:137` · Qualified name: `src/reinvention_ai_enterprise_memory/config/database.py::ProjectsTable` · Persistence: persisted (📦)_

**Annotations:** `sqlalchemy`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `project_id` | `String` | no | yes | — | — |
| `tenant_id` | `String` | no | — | — | — |
| `project_name` | `String` | no | — | — | — |
| `description` | `String` | yes | — | — | — |
| `classification_context` | `String` | no | — | — | — |
| `language` | `String` | no | — | — | — |
| `milvus_collection_name` | `String` | no | — | — | — |
| `embedding_dimension` | `Integer` | no | — | — | — |
| `project_status` | `String` | no | — | — | — |
| `purged_at` | `DateTime` | yes | — | — | — |
| `created_at` | `DateTime` | no | — | — | — |
| `updated_at` | `DateTime` | no | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
