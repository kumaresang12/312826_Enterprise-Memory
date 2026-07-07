# Module — `src/reinvention_ai_enterprise_memory/core/processors` (LLD)

The `src/reinvention_ai_enterprise_memory/core/processors` module serves as the document processing layer that orchestrates an ETL pipeline for the enterprise memory system. Its primary responsibility is to accept raw document bytes, detect their type, parse and chunk the content, then enrich each chunk with metadata and topic-modeling signals before embedding generation. With a fan-in of 6 and fan-out of 3, this module occupies a mid-layer position: it composes utilities from `core.chunkers`, `core.parsers`, and `core.topic_modelers` while being consumed by `core.orchestrators`, `services`, `services.arc`, and the top-level package itself.

The public surface exports five symbols—`DocumentProcessor`, `ETLProcessor`, `TopicModeler`, `LiteLLMEmbedding`, and `LiteLLMEmbeddingService`—spanning both the document pipeline (`document_processor.py`) and the LiteLLM Proxy-backed embedding service (`litellm_embedding.py`). This dual concern (pipeline orchestration plus external LLM integration) slightly broadens the module's scope, coupling ETL logic with tenant-isolated batch embedding and completion calls. The high fan-in suggests this module is a frequent integration point; downstream modules depend on it to provide both processed document chunks and embedding vectors in a single composition.

For a detailed file-by-file breakdown of the pipeline stages and embedding service implementation, consult the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/core/processors`, which enumerates the three files and their individual responsibilities within the ETL flow.

_Domain hint: `Enterprise document ingestion and embedding for AI-powered memory/RAG systems`_

## Responsibility

Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that ingests raw document bytes, detects document types, parses and chunks content, and enriches chunks with metadata and topic-modeling signals. It also exposes a LiteLLM Proxy-backed service for generating embeddings and LLM completions with tenant isolation and batch support. It composes lower-level utilities from `core.chunkers`, `core.parsers`, and `core.topic_modelers`, and is consumed by higher layers including `core.orchestrators`, top-level `services` (notably `services.arc`), and tests.

## At a glance

| Dimension | Value |
|---|---|
| Files | 3 |
| Public surface | 5 symbol(s) |
| Collaborators | 6 |
| Fan-in | 6 module(s) |
| Fan-out | 3 module(s) |

## Public surface

- `DocumentProcessor`
- `LiteLLMEmbedding`
- `TopicModeler`
- `ETLProcessor`
- `LiteLLMEmbeddingService`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`src/reinvention_ai_enterprise_memory/core/orchestrators`](./src__reinvention_ai_enterprise_memory__core__orchestrators.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/services/arc`](./src__reinvention_ai_enterprise_memory__services__arc.md)
- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/core/chunkers`](./src__reinvention_ai_enterprise_memory__core__chunkers.md)
- [`src/reinvention_ai_enterprise_memory/core/parsers`](./src__reinvention_ai_enterprise_memory__core__parsers.md)
- [`src/reinvention_ai_enterprise_memory/core/topic_modelers`](./src__reinvention_ai_enterprise_memory__core__topic_modelers.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/processors/__init__.py` | This file serves as the package initialization module for the processors subpackage, which provid… | `DocumentProcessor`, `LiteLLMEmbedding` |
| `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py` | This file provides the core ETL (Extract, Transform, Load) pipeline for processing documents. It… | `DocumentProcessor`, `TopicModeler`, `ETLProcessor` |
| `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py` | This file provides a service class (LiteLLMEmbeddingService) for generating text embeddings and L… | `LiteLLMEmbeddingService` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__processors.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
