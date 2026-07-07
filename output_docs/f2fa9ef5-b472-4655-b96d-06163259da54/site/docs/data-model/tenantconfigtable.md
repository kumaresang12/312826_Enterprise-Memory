# Entity — `TenantConfigTable`

_Source: `src/reinvention_ai_enterprise_memory/config/database.py:72` · Qualified name: `src/reinvention_ai_enterprise_memory/config/database.py::TenantConfigTable` · Persistence: persisted (📦)_

**Annotations:** `sqlalchemy`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `tenant_id` | `String` | no | yes | — | — |
| `classification_context` | `String` | no | yes | — | — |
| `tenant_name` | `String` | no | — | — | — |
| `region` | `String` | no | — | — | — |
| `model_name` | `String` | no | — | — | — |
| `embedding_model_id` | `String` | no | — | — | — |
| `litellm_mode` | `String` | no | — | — | — |
| `litellm_api_key` | `String` | yes | — | — | — |
| `litellm_proxy_url` | `String` | yes | — | — | — |
| `litellm_team_id` | `String` | yes | — | — | — |
| `litellm_team_key` | `String` | yes | — | — | — |
| `embedding_batch_size` | `Integer` | no | — | — | — |
| `embedding_max_text_chars` | `Integer` | no | — | — | — |
| `embedding_request_connect_timeout` | `Integer` | no | — | — | — |
| `embedding_request_read_timeout` | `Integer` | no | — | — | — |
| `embedding_request_timeout_retries` | `Integer` | no | — | — | — |
| `litellm_llm_request_timeout` | `Integer` | no | — | — | — |
| `chunking_strategy` | `String` | no | — | — | — |
| `max_chunk_size` | `Integer` | no | — | — | — |
| `chunk_overlap` | `Integer` | no | — | — | — |
| `paragraphs_per_chunk` | `Integer` | no | — | — | — |
| `sentences_per_chunk` | `Integer` | no | — | — | — |
| `min_chunk_size` | `Integer` | no | — | — | — |
| `similarity_threshold` | `Float` | no | — | — | — |
| `topic_modeling_strategy` | `String` | no | — | — | — |
| `n_topics` | `Integer` | no | — | — | — |
| `min_cluster_size` | `Integer` | no | — | — | — |
| `document_parser` | `String` | no | — | — | — |
| `vector_store_type` | `String` | no | — | — | — |
| `retrieval_method` | `String` | no | — | — | — |
| `retrieval_multiplication_factor` | `Float` | no | — | — | — |
| `rerank_chunks` | `Boolean` | no | — | — | — |
| `retrieval_max_ingestion_ids` | `Integer` | no | — | — | — |
| `language` | `String` | no | — | — | — |
| `generate_presigned_url` | `Boolean` | no | — | — | — |
| `presigned_url_expiry_minutes` | `Integer` | no | — | — | — |
| `is_active` | `Boolean` | no | — | — | — |
| `created_at` | `DateTime` | no | — | — | — |
| `updated_at` | `DateTime` | no | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
