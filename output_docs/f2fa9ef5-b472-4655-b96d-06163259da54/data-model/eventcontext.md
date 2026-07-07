# Entity — `EventContext`

_Source: `event-library/src/event_library/event_service.py:26` · Qualified name: `event-library/src/event_library/event_service.py::EventContext` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `schema_version` | `Optional[str]` | yes | — | — | — |
| `tenant_id` | `Optional[str]` | yes | — | — | — |
| `region` | `Optional[str]` | yes | — | — | — |
| `trace_id` | `Optional[str]` | yes | — | — | — |
| `user_id` | `Optional[str]` | yes | — | — | — |
| `run_id` | `Optional[str]` | yes | — | — | — |
| `step_id` | `Optional[str]` | yes | — | — | — |
| `actor_type` | `Optional[str]` | yes | — | — | — |
| `workflow_id` | `Optional[str]` | yes | — | — | — |
| `connector_id` | `Optional[str]` | yes | — | — | — |
| `tool_id` | `Optional[str]` | yes | — | — | — |
| `artifact_id` | `Optional[str]` | yes | — | — | — |
| `memory_id` | `Optional[str]` | yes | — | — | — |
| `asset_id` | `Optional[str]` | yes | — | — | — |
| `document_id` | `Optional[str]` | yes | — | — | — |
| `status` | `Optional[str]` | yes | — | — | — |
| `latency_ms` | `Optional[int]` | yes | — | — | — |
| `token_count` | `Optional[int]` | yes | — | — | — |
| `source` | `Optional[str]` | yes | — | — | — |
| `jwt_token` | `Optional[str]` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
