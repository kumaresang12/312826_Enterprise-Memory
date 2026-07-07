# Entity — `PresignedUrlInfo`

_Source: `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:23` · Qualified name: `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py::PresignedUrlInfo` · Persistence: transient (🧱)_

**Annotations:** `dataclass`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `url` | `str  # The pre-signed GET URL` | no | — | — | — |
| `expires_at` | `datetime  # UTC timestamp when URL expires` | no | — | — | — |
| `expires_in_seconds` | `int  # Seconds until expiration (useful for consumers)` | no | — | — | — |
| `bucket` | `str  # MinIO bucket name` | no | — | — | — |
| `object_name` | `str  # Full object path in bucket` | no | — | — | — |
| `file_size` | `Optional[int]` | yes | — | — | — |
| `content_type` | `Optional[str]` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
