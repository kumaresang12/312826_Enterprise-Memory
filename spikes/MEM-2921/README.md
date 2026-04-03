# Enterprise Memory Kafka Event Catalog

## Ticket Reference

- **Ticket ID:** RIAI-2921  
- **Title:** Kafka Events Analysis  
- **Link:** https://acn-reinvention-ai.atlassian.net/browse/RIAI-2921  

---

## 1. Purpose

This document defines the Kafka events emitted by Enterprise Memory to support:
- Ingestion workflows  
- Retrieval operations  
- Retry / DLQ handling  
- Project lifecycle observability  

---

## 2. Event Catalog

| Event Type | Trigger | Producer Service | Status Values | Key Payload Fields |
|-----------|--------|------------------|--------------|-------------------|
| **INGESTION_REQUEST_RECEIVED** | Ingestion API request received | app | success | tenant_id, classification_context, language, file_count, product_caller, batch_mode |
| **INGESTION_REQUEST_ACCEPTED** | Request validated and queued to Kafka | app | success | ingestion_id, total_documents, successful_uploads, failed_uploads |
| **INGESTION_REQUEST_FAILED** | Validation/system error in ingestion flow | app | failure | http_status (if available), error, request context |
| **DOCUMENT_INGESTION** | Document ingestion event for processing | app | pending | ingestion_id, document_id, tenant_id, filename, file_size, minio_path, classification_context, language, model/chunking info |
| **DOCUMENT_INGESTION (retry_count > 0)** | Retry attempt for failed processing | kafka-consumer-* | pending | Above + retry_count |
| **DOCUMENT_INGESTION_DLQ** | Max retries exceeded, moved to DLQ | kafka-consumer-* | failure | Original payload + dlq.error_message, dlq.original_topic, dlq.retry_count |
| **RETRIEVAL_REQUEST_RECEIVED** | Retrieval API request received | app | success | tenant_id, classification_context, language, query, source_id |
| **RETRIEVAL_RESPONSE_SENT** | Retrieval response returned (cache hit/miss) | app | success | total_results, cache_hit, retrieval context |
| **RETRIEVAL_REQUEST_FAILED** | Retrieval flow failure | app | failure | error, request context |
| **PROJECT_INIT_REQUESTED** | Project init API request received | app | success | tenant_id, classification_context, language, project_name, project_id |
| **PROJECT_INIT_COMPLETED** | Project created successfully | app | success | project_id, project_name, milvus_collection_name |
| **PROJECT_INIT_FAILED** | Project init failed | app | failure | error, request context |
| **RETRIEVAL_MATCH_EVALUATED** | Retrieval scoring/filtering completed | app | success | collection_name, retrieval_method, thresholds, candidate_k, chunk_limit, total_candidates_before_filter, total_matches_after_filter, matched_documents |
| **RETRIEVAL_MATCH_RETURNED** | Final ranked chunks returned to user | app | success | collection_name, total_results, returned_chunks_count, matched_chunks (top N), cache_hit |

---

## 3. Data Sharing Rules

- Share only the required fields for cross-team usage  
- Mask or exclude sensitive information (e.g., keys, tokens, secrets)  
- Use `trace_id` as the primary correlation identifier across systems  
- Maintain explicit versioning using `event_version`  

---

## 4. Consumer Guidance

- Parse messages based on `event_type`  
- Treat unknown fields as forward-compatible  
- Use `timestamp` and `trace_id` for ordering and correlation  
- Handle retries and DLQ scenarios using `retry_count` and `*_DLQ` semantics  