# Entity — `CacheMetrics`

_Source: `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:22` · Qualified name: `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::CacheMetrics` · Persistence: transient (🧱)_

**Annotations:** `dataclass`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `cache_hits` | `int` | yes | — | — | — |
| `cache_misses` | `int` | yes | — | — | — |
| `cache_hit_latency_sum` | `float` | yes | — | — | — |
| `cache_miss_latency_sum` | `float` | yes | — | — | — |
| `retrieval_latency_sum` | `float` | yes | — | — | — |
| `cache_set_operations` | `int` | yes | — | — | — |
| `cache_invalidations` | `int` | yes | — | — | — |
| `cache_errors` | `int` | yes | — | — | — |
| `last_reset` | `datetime` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
