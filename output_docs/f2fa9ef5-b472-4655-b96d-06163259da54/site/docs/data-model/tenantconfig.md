# Entity — `TenantConfig`

_Source: `src/reinvention_ai_enterprise_memory/models/tenant_config.py:9` · Qualified name: `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` · Persistence: transient (🧱)_

**Annotations:** `pydantic.BaseModel`

## Focused diagram

_No relations to render — this entity has no typed relations to other entities in the codebase, and no other entity references it. See the fields table below for its standalone shape._

## Fields

| Name | Type | Optional | PK | FK | Relation |
|---|---|---|---|---|---|
| `tenant_id` | `str` | yes | — | — | — |
| `classification_context` | `str` | yes | — | — | — |
| `tenant_name` | `str` | yes | — | — | — |
| `region` | `str` | yes | — | — | — |
| `model_name` | `str` | yes | — | — | — |
| `embedding_model_id` | `str` | yes | — | — | — |
| `litellm_mode` | `str` | yes | — | — | — |
| `litellm_api_key` | `Optional[str]` | yes | — | — | — |
| `litellm_proxy_url` | `Optional[str]` | yes | — | — | — |
| `litellm_team_id` | `Optional[str]` | yes | — | — | — |
| `litellm_team_key` | `Optional[str]` | yes | — | — | — |
| `embedding_batch_size` | `Optional[int]` | yes | — | — | — |
| `embedding_max_text_chars` | `Optional[int]` | yes | — | — | — |
| `embedding_request_connect_timeout` | `Optional[int]` | yes | — | — | — |
| `embedding_request_read_timeout` | `Optional[int]` | yes | — | — | — |
| `embedding_request_timeout_retries` | `Optional[int]` | yes | — | — | — |
| `litellm_llm_request_timeout` | `Optional[int]` | yes | — | — | — |
| `chunking_strategy` | `str` | yes | — | — | — |
| `max_chunk_size` | `Optional[int]` | yes | — | — | — |
| `chunk_overlap` | `Optional[int]` | yes | — | — | — |
| `paragraphs_per_chunk` | `Optional[int]` | yes | — | — | — |
| `sentences_per_chunk` | `Optional[int]` | yes | — | — | — |
| `min_chunk_size` | `Optional[int]` | yes | — | — | — |
| `similarity_threshold` | `Optional[float]` | yes | — | — | — |
| `topic_modeling_strategy` | `str` | yes | — | — | — |
| `n_topics` | `Optional[int]` | yes | — | — | — |
| `min_cluster_size` | `Optional[int]` | yes | — | — | — |
| `document_parser` | `str` | yes | — | — | — |
| `vector_store_type` | `str` | yes | — | — | — |
| `retrieval_method` | `str` | yes | — | — | — |
| `retrieval_multiplication_factor` | `float` | yes | — | — | — |
| `rerank_chunks` | `bool` | yes | — | — | — |
| `retrieval_max_ingestion_ids` | `int` | yes | — | — | — |
| `language` | `str` | yes | — | — | — |
| `generate_presigned_url` | `bool` | yes | — | — | — |
| `presigned_url_expiry_minutes` | `Optional[int]` | yes | — | — | — |
| `is_active` | `bool` | yes | — | — | — |

## Outbound relations

_No outbound relations._

## Inbound relations

_No other entity in this codebase references this entity._

---

See also: [Data model index](index.md) — full ER diagram and entities table.
