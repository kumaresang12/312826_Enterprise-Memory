# Entity — `PurgeSettings`

_Source: `src/reinvention_ai_enterprise_memory/config/purge_configs.py:64` · Qualified name: `src/reinvention_ai_enterprise_memory/config/purge_configs.py::PurgeSettings` · Persistence: transient (🧱)_

**Annotations:** `dataclass`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `enabled` | `bool` | no | — | — | — |
| `dry_run` | `bool` | no | — | — | — |
| `timezone_name` | `str` | no | — | — | — |
| `project_init_ttl_days` | `float` | no | — | — | — |
| `rag_latest_ttl_days` | `float` | no | — | — | — |
| `rag_non_latest_ttl_days` | `float` | no | — | — | — |
| `batch_size` | `int` | no | — | — | — |
| `runtime_schema_sync` | `bool` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
