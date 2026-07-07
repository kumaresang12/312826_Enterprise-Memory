# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Dead-code candidates

Exported symbols (functions, methods, classes, interfaces) with **zero internal callers** *and* **zero references from any test file**. Conservative: we only flag symbols where both signals agree; a single test reference or single intra-module call removes the candidate.

Test files are detected by path pattern: anything under `tests/` or `test/`, anything ending in `_test.py`, `.test.{js,jsx,ts,tsx}`, or `Test.{js,jsx,ts,tsx}`, plus files starting with `test_`.

False positives are common for: framework entry points (FastAPI / Flask handlers — they're called by the framework, not by user code), ORM models (SQLAlchemy `declarative_base` registers them implicitly), and anything imported via reflection. Skim before deleting.

24 candidate(s) across 12 module(s).

## `QATests/RIAI-698`

| Kind | Symbol | Source |
|---|---|---|
| `interface` | `BatchIngestionEntry` | `QATests/RIAI-698/riai698.shared.ts:35` |
| `interface` | `TablePersistenceVerificationResponse` | `QATests/RIAI-698/riai698.shared.ts:43` |
| `interface` | `SourceMetadataVerificationResponse` | `QATests/RIAI-698/riai698.shared.ts:52` |
| `interface` | `IngestionDetailResponse` | `QATests/RIAI-698/riai698.shared.ts:60` |

## `event-library/src/event_library`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `Config` | `event-library/src/event_library/config.py:9` |

## `src/reinvention_ai_enterprise_memory/core/chunkers`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `ChunkerFactory` | `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py:23` |

## `src/reinvention_ai_enterprise_memory/core/parsers`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `DocumentTypeDetector` | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:37` |
| `class` | `DocumentParserFactory` | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:14` |

## `src/reinvention_ai_enterprise_memory/core/processors`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `DocumentProcessor` | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:21` |
| `class` | `TopicModeler` | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:102` |

## `src/reinvention_ai_enterprise_memory/core/ranking`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `BM25Ranker` | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:16` |
| `class` | `BM25HybridScore` | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:262` |

## `src/reinvention_ai_enterprise_memory/core/topic_modelers`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `TopicModelerFactory` | `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py:18` |

## `src/reinvention_ai_enterprise_memory/core/vectorstores`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `VectorStoreFactory` | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py:24` |
| `class` | `VectorStoreFactory` | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py:17` |

## `src/reinvention_ai_enterprise_memory/models`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `Config` | `src/reinvention_ai_enterprise_memory/models/ingestion.py:44` |
| `class` | `Config` | `src/reinvention_ai_enterprise_memory/models/ingestion.py:85` |
| `class` | `Config` | `src/reinvention_ai_enterprise_memory/models/ingestion.py:166` |
| `class` | `Config` | `src/reinvention_ai_enterprise_memory/models/ingestion.py:229` |
| `class` | `Config` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:74` |

## `src/reinvention_ai_enterprise_memory/services`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `RetrievalService` | `src/reinvention_ai_enterprise_memory/services/retrieval_service.py:25` |

## `src/reinvention_ai_enterprise_memory/services/arc`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `SelectionResult` | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:42` |

## `src/reinvention_ai_enterprise_memory/utils`

| Kind | Symbol | Source |
|---|---|---|
| `class` | `QueryNormalizer` | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:19` |
| `class` | `InputValidator` | `src/reinvention_ai_enterprise_memory/utils/validator.py:12` |
