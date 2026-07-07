# Entity — `SelectionResult`

_Source: `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:42` · Qualified name: `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py::SelectionResult` · Persistence: transient (🧱)_

**Annotations:** `dataclass`

## Focused diagram

_SelectionResult plus 1 1-hop neighbour(s). Edge direction follows the relation cardinality detected by the diagram-agent._

```mermaid
erDiagram
  SelectionResult {
    string entities
    string chunks
    string metadata
  }
  Entity {
    string entity_type
    string slug
    string confidence
    int chunk_count
    string content_types
    string companion_data
    string companion_summary
  }
  SelectionResult ||--o{ Entity : entities
```

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `entities` | `list[Entity]` | no | — | — | [Entity](entity.md) (1 → many) |
| `chunks` | `list[dict]` | no | — | — | — |
| `metadata` | `dict` | no | — | — | — |

## Outbound relations

- `entities` → [Entity](entity.md) (1 → many) — `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py`

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
