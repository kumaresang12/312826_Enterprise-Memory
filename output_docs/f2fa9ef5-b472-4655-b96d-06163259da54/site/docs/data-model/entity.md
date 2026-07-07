# Entity — `Entity`

_Source: `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:29` · Qualified name: `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py::Entity` · Persistence: transient (🧱)_

**Annotations:** `dataclass`

## Focused diagram

_Entity plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  Entity {
    string entity_type
    string slug
    string confidence
    int chunk_count
    string content_types
    string companion_data
    string companion_summary
  }
  SelectionResult {
    string entities
    string chunks
    string metadata
  }
  SelectionResult ||--o{ Entity : entities
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `entity_type` | `str  # "solution" or "asset"` | no | — | — | — |
| `slug` | `str` | no | — | — | — |
| `confidence` | `float  # max similarity percentage from chunks` | no | — | — | — |
| `chunk_count` | `int` | yes | — | — | — |
| `content_types` | `list[str]` | yes | — | — | — |
| `companion_data` | `dict | None` | yes | — | — | — |
| `companion_summary` | `str | None` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

- [SelectionResult](selectionresult.md) via `entities` (1 → many) — `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py`

---

See also: [Data model index](index.md) — full ER diagram and entities table.
