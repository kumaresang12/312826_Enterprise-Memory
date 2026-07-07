# Module — `src/reinvention_ai_enterprise_memory/core/processors`

_Domain hint: `Enterprise document ingestion and embedding for AI-powered memory/RAG systems`_

## Responsibility

Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that ingests raw document bytes, detects document types, parses and chunks content, and enriches chunks with metadata and topic-modeling signals. It also exposes a LiteLLM Proxy-backed service for generating embeddings and LLM completions with tenant isolation and batch support. It composes lower-level utilities from `core.chunkers`, `core.parsers`, and `core.topic_modelers`, and is consumed by higher layers including `core.orchestrators`, top-level `services` (notably `services.arc`), and tests.

## Public surface

- `DocumentProcessor`
- `LiteLLMEmbedding`
- `TopicModeler`
- `ETLProcessor`
- `LiteLLMEmbeddingService`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/chunkers`
- `src/reinvention_ai_enterprise_memory/core/parsers`
- `src/reinvention_ai_enterprise_memory/core/topic_modelers`
- `src/reinvention_ai_enterprise_memory/core/orchestrators`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/services/arc`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/processors/__init__.py` | This file serves as the package initialization module for the processors subpackage, which provid… | `DocumentProcessor`, `LiteLLMEmbedding` |
| `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py` | This file provides the core ETL (Extract, Transform, Load) pipeline for processing documents. It… | `DocumentProcessor`, `TopicModeler`, `ETLProcessor` |
| `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py` | This file provides a service class (LiteLLMEmbeddingService) for generating text embeddings and L… | `LiteLLMEmbeddingService` |

---

See also: [Modules index](index.md) — every module in this run.
