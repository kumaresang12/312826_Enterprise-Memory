# Module — `src/reinvention_ai_enterprise_memory/core/chunkers` (LLD)

The `src/reinvention_ai_enterprise_memory/core/chunkers` module serves as the text segmentation layer for the enterprise memory pipeline, exposing 11 strategy implementations through a unified `BaseChunker` interface and a central `ChunkerFactory` registry. With a fan-in of 2 and fan-out of 0, this is a classic leaf module: it implements low-level segmentation logic consumed by `core/orchestrators` and `core/processors` but depends on no other modules within the codebase. The factory pattern here supports runtime strategy selection by name—clients request "paragraph", "semantic", or "heading_aware" and receive the corresponding chunker instance without coupling to concrete classes.

The public surface spans fixed-size (`FixedSizeChunker`), linguistic (`ParagraphChunker`, `SentenceChunker`), structural (`HeadingAwareChunker`, `HierarchicalChunker`), and embedding-informed (`SemanticChunker`, `MeaningfulChunker`) strategies, plus a `RecursiveChunker` for fallback subdivision and a `TokenBasedChunker` for LLM context-window alignment. All concrete implementations satisfy the `BaseChunker` contract, ensuring uniform error handling and chunk metadata across the pipeline. The factory's registration mechanism allows extension points—new chunkers can be added without modifying upstream orchestrators, preserving the Open/Closed principle at the orchestration boundary.

For a complete file listing and per-file purpose statements, consult the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/core/chunkers`.

_Domain hint: `Document preprocessing / text segmentation for RAG and enterprise memory pipelines`_

## Responsibility

Provides a pluggable text chunking subsystem for splitting documents into retrieval-friendly segments using multiple strategies (fixed-size, sentence, paragraph, token-based, recursive, meaningful, heading-aware, hierarchical, and semantic). All concrete chunkers implement the `BaseChunker` interface and are discoverable via `ChunkerFactory`, which maps strategy names to implementations and supports dynamic registration. Consumed by `core/orchestrators` and `core/processors` to segment ingested content prior to embedding, indexing, or downstream processing.

## At a glance

| Dimension | Value |
|---|---|
| Files | 12 |
| Public surface | 11 symbol(s) |
| Collaborators | 2 |
| Fan-in | 2 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `BaseChunker`
- `ChunkerFactory`
- `ParagraphChunker`
- `SentenceChunker`
- `FixedSizeChunker`
- `MeaningfulChunker`
- `RecursiveChunker`
- `SemanticChunker`
- `HeadingAwareChunker`
- `HierarchicalChunker`
- `TokenBasedChunker`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory/core/orchestrators`](./src__reinvention_ai_enterprise_memory__core__orchestrators.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/chunkers/__init__.py` | This file serves as the main entry point for the chunkers module, aggregating and exposing all ch… | `base_chunker`, `paragraph_chunker`, `sentence_chunker`, … (+8) |
| `src/reinvention_ai_enterprise_memory/core/chunkers/base_chunker.py` | Defines the abstract base class for text chunking implementations, providing a common interface f… | `BaseChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py` | Factory module that provides a centralized registry and creation mechanism for different text chu… | `ChunkerFactory` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/fixed_size_chunker.py` | This file provides a fixed-size text chunking implementation that splits text into chunks of a sp… | `FixedSizeChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/heading_aware_chunker.py` | This file implements a heading-aware text chunker that intelligently splits documents into chunks… | `HeadingAwareChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/hierarchical_chunker.py` | This file implements a hierarchical chunking strategy that breaks text into multi-level chunks (s… | `HierarchicalChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/meaningful_chunker.py` | This file implements a text chunker that splits content along semantic boundaries (paragraphs and… | `MeaningfulChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/paragraph_chunker.py` | This file implements a paragraph-based text chunking strategy that splits documents into semantic… | `ParagraphChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/recursive_chunker.py` | This file implements a recursive text chunker that splits text using multiple hierarchical separa… | `RecursiveChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/semantic_chunker.py` | Implements a SemanticChunker that splits text into semantically coherent chunks by analyzing sent… | `SemanticChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/sentence_chunker.py` | This file provides a sentence-based text chunking implementation that splits text into chunks by… | `SentenceChunker` |
| `src/reinvention_ai_enterprise_memory/core/chunkers/token_based_chunker.py` | Provides a TokenBasedChunker class that splits text into manageable chunks based on token count u… | `TokenBasedChunker` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__chunkers.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
