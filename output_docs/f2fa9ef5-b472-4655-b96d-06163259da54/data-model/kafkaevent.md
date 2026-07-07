# Entity — `KafkaEvent`

_Source: `event-library/src/event_library/event_service.py:59` · Qualified name: `event-library/src/event_library/event_service.py::KafkaEvent` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `event_id` | `UUID4` | yes | — | — | — |
| `event_type` | `str` | no | — | — | — |
| `event_category` | `str` | no | — | — | — |
| `sub_topic` | `str` | yes | — | — | — |
| `event_time` | `datetime` | yes | — | — | — |
| `schema_version` | `str` | no | — | — | — |
| `tenant_id` | `str` | no | — | — | — |
| `region` | `str` | no | — | — | — |
| `trace_id` | `str` | no | — | — | — |
| `run_id` | `str` | no | — | — | — |
| `user_id` | `str` | no | — | — | — |
| `actor_type` | `Optional[str]` | yes | — | — | — |
| `step_id` | `Optional[str]` | yes | — | — | — |
| `workflow_id` | `Optional[str]` | yes | — | — | — |
| `connector_id` | `Optional[str]` | yes | — | — | — |
| `tool_id` | `Optional[str]` | yes | — | — | — |
| `artifact_id` | `Optional[str]` | yes | — | — | — |
| `memory_id` | `Optional[str]` | yes | — | — | — |
| `asset_id` | `Optional[str]` | yes | — | — | — |
| `document_id` | `Optional[str]` | yes | — | — | — |
| `status` | `Optional[str]` | yes | — | — | — |
| `error_code` | `Optional[str]` | yes | — | — | — |
| `latency_ms` | `Optional[int]` | yes | — | — | — |
| `token_count` | `Optional[int]` | yes | — | — | — |
| `payload` | `Optional[Dict[str, Any]]` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
