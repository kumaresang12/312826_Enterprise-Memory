# Entity — `ProjectInitResponse`

_Source: `src/reinvention_ai_enterprise_memory/models/project.py:46` · Qualified name: `src/reinvention_ai_enterprise_memory/models/project.py::ProjectInitResponse` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `project_id` | `str` | yes | — | — | — |
| `tenant_id` | `str` | yes | — | — | — |
| `project_name` | `str` | yes | — | — | — |
| `description` | `Optional[str]` | yes | — | — | — |
| `classification_context` | `str` | yes | — | — | — |
| `language` | `str` | yes | — | — | — |
| `milvus_collection_name` | `str` | yes | — | — | — |
| `status` | `str` | yes | — | — | — |
| `message` | `str` | yes | — | — | — |
| `created_at` | `str` | yes | — | — | — |
| `updated_at` | `Optional[str]` | yes | — | — | — |
| `metadata` | `Optional[Dict[str, Any]]` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

## Used by routes

API endpoints whose request or response schema references this entity (detected from `RouteDetail.request_body.ref_entity` / `RouteResponse.ref_entity`).

| Method | Path | Where | Source |
|---|---|---|---|
| `POST` | [/v1/projects/init](../api-reference/routes/post__v1_projects_init.md) | response 201 | `src/reinvention_ai_enterprise_memory/app.py:2293` |

---

See also: [Data model index](index.md) — full ER diagram and entities table.
