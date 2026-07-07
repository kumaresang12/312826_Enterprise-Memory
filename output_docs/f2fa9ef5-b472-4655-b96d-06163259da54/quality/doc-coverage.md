# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Doc coverage (per-symbol)

Every public, documentable symbol in non-test files, with a 'Has docstring?' verdict. Languages whose docstrings live **before** the declaration (JSDoc, Javadoc, Rustdoc, Go doc) aren't detectable from the chunk text alone — the parser hands us the declaration without the preceding comment block. Those rows are reported as **undetected**, never as undocumented, so the page never lies about coverage.

| Signal | Value |
|---|---|
| Public documentable symbols | 535 |
| Detection-supported (Python today) | 529 |
| Documented | 475 |
| Undocumented | 54 |
| Undetected (language-limited) | 6 |
| Coverage ratio (over detected) | 89% (475/529) |

## Undetected by language

These languages need a doc-detector plugin before we can score their symbols. Until then their symbols don't drag the coverage ratio down — they sit in the 'undetected' bucket.

| Language | Undetected symbols |
|---|---|
| `typescript` | 6 |

## Symbols by module (detection-supported only)

Undocumented symbols within each module render first (the 'go fix this' priority).

### `dev_setup`

_9 symbol(s); 9 documented (100% (9/9))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `LiteLLMTeam` | `class` | ✅ yes | `dev_setup/litellm_team.py:13` |
| `check_or_create_team` | `function` | ✅ yes | `dev_setup/litellm_team.py:294` |
| `create_team` | `function` | ✅ yes | `dev_setup/litellm_team.py:54` |
| `create_tenant` | `function` | ✅ yes | `dev_setup/create_tenant.py:32` |
| `generate_team_key` | `function` | ✅ yes | `dev_setup/litellm_team.py:207` |
| `get_team_info` | `function` | ✅ yes | `dev_setup/litellm_team.py:133` |
| `main` | `function` | ✅ yes | `dev_setup/create_tenant.py:253` |
| `update_team` | `function` | ✅ yes | `dev_setup/litellm_team.py:165` |
| `verify_connection` | `function` | ✅ yes | `dev_setup/litellm_team.py:29` |

### `event-library/src/event_library`

_11 symbol(s); 7 documented (63% (7/11))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `Config` | `class` | ❌ no | `event-library/src/event_library/config.py:9` |
| `KafkaEventService` | `class` | ❌ no | `event-library/src/event_library/event_service.py:187` |
| `Settings` | `class` | ❌ no | `event-library/src/event_library/config.py:5` |
| `close` | `function` | ❌ no | `event-library/src/event_library/publish_service.py:192` |
| `EventContext` | `class` | ✅ yes | `event-library/src/event_library/event_service.py:26` |
| `KafkaEvent` | `class` | ✅ yes | `event-library/src/event_library/event_service.py:59` |
| `KafkaPublishService` | `class` | ✅ yes | `event-library/src/event_library/publish_service.py:74` |
| `emit` | `function` | ✅ yes | `event-library/src/event_library/event_service.py:224` |
| `event_context_from_jwt` | `function` | ✅ yes | `event-library/src/event_library/event_service.py:268` |
| `publish` | `function` | ✅ yes | `event-library/src/event_library/publish_service.py:134` |
| `send_event` | `function` | ✅ yes | `event-library/src/event_library/__init__.py:75` |

### `src/reinvention_ai_auth_shim`

_11 symbol(s); 1 documented (9% (1/11))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `AuthShimMiddleware` | `class` | ❌ no | `src/reinvention_ai_auth_shim/fastapi_adapter.py:63` |
| `TokenClaims` | `class` | ❌ no | `src/reinvention_ai_auth_shim/models.py:4` |
| `build_token_claims` | `function` | ❌ no | `src/reinvention_ai_auth_shim/models.py:21` |
| `check_decision` | `function` | ❌ no | `src/reinvention_ai_auth_shim/decision_client.py:10` |
| `dispatch` | `function` | ❌ no | `src/reinvention_ai_auth_shim/fastapi_adapter.py:68` |
| `exchange_token` | `function` | ❌ no | `src/reinvention_ai_auth_shim/token_exchange.py:28` |
| `extract_realm` | `function` | ❌ no | `src/reinvention_ai_auth_shim/models.py:11` |
| `get_token_claims` | `function` | ❌ no | `src/reinvention_ai_auth_shim/fastapi_adapter.py:119` |
| `refresh_settings` | `function` | ❌ no | `src/reinvention_ai_auth_shim/token_exchange.py:23` |
| `validate_token` | `function` | ❌ no | `src/reinvention_ai_auth_shim/jwt_validator.py:91` |
| `refresh_settings` | `function` | ✅ yes | `src/reinvention_ai_auth_shim/jwt_validator.py:23` |

### `src/reinvention_ai_enterprise_memory`

_8 symbol(s); 6 documented (75% (6/8))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `initialize_project` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| `retrieve_documents` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/app.py:858` |
| `cache_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| `create_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:291` |
| `get_ingestion_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:783` |
| `reset_cache_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:2489` |
| `root` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:179` |
| `startup_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/app.py:152` |

### `src/reinvention_ai_enterprise_memory/config`

_9 symbol(s); 5 documented (55% (5/9))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `PurgeSettings` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:64` |
| `env_bool` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:14` |
| `from_env` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:75` |
| `resolve_purge_timezone` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:21` |
| `ProjectsTable` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/config/database.py:137` |
| `TenantConfigTable` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/config/database.py:72` |
| `compute_project_cutoff_utc_naive` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/config/purge_configs.py:32` |
| `get_db` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/config/database.py:183` |
| `get_table_name` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/config/database.py:51` |

### `src/reinvention_ai_enterprise_memory/core/adapters`

_54 symbol(s); 54 documented (100% (54/54))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `KafkaEventProducer` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:30` |
| `MilvusAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:34` |
| `MinIOAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:60` |
| `PostgresRawAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:16` |
| `PresignedUrlInfo` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:23` |
| `RedisAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:17` |
| `client` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:47` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:432` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:869` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:201` |
| `create_collection` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:90` |
| `create_conversation_history_table` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:231` |
| `create_raw_documents_table` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:85` |
| `delete` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:100` |
| `delete_by_ingestion_and_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:814` |
| `delete_by_ingestion_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:781` |
| `delete_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:213` |
| `download_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:190` |
| `drop_collection` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:335` |
| `exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:118` |
| `generate_presigned_url_with_metadata` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:260` |
| `get` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:76` |
| `get_collection_stats` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:854` |
| `get_conversation_history` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:282` |
| `get_kafka_producer` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py:26` |
| `get_kafka_producer` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:448` |
| `get_milvus_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py:40` |
| `get_milvus_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:903` |
| `get_minio_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py:33` |
| `get_minio_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:368` |
| `get_object_stat` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:340` |
| `get_postgres_raw_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py:47` |
| `get_postgres_raw_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:306` |
| `get_raw_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:168` |
| `get_redis_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/__init__.py:19` |
| `get_redis_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:208` |
| `hgetall` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:174` |
| `hset` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:160` |
| `incr` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:126` |
| `insert_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:357` |
| `list_documents` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:236` |
| `lpush` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:134` |
| `pipeline` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:189` |
| `publish_batch_events` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:199` |
| `publish_ingestion_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:127` |
| `publish_to_dlq` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/kafka_adapter.py:390` |
| `rpop` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:146` |
| `search_raw_documents` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:182` |
| `search_similar_semantic` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/milvus_adapter.py:503` |
| `set` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/redis_adapter.py:54` |
| `store_conversation` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:255` |
| `store_raw_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/postgres_raw_adapter.py:115` |
| `to_dict` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:47` |
| `upload_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/adapters/minio_adapter.py:138` |

### `src/reinvention_ai_enterprise_memory/core/chunkers`

_25 symbol(s); 25 documented (100% (25/25))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `BaseChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/base_chunker.py:10` |
| `ChunkerFactory` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py:23` |
| `FixedSizeChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/fixed_size_chunker.py:14` |
| `HeadingAwareChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/heading_aware_chunker.py:25` |
| `HierarchicalChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/hierarchical_chunker.py:24` |
| `MeaningfulChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/meaningful_chunker.py:16` |
| `ParagraphChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/paragraph_chunker.py:14` |
| `RecursiveChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/recursive_chunker.py:18` |
| `SemanticChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/semantic_chunker.py:45` |
| `SentenceChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/sentence_chunker.py:15` |
| `TokenBasedChunker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/token_based_chunker.py:32` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/base_chunker.py:13` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/fixed_size_chunker.py:17` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/heading_aware_chunker.py:64` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/hierarchical_chunker.py:46` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/meaningful_chunker.py:19` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/paragraph_chunker.py:17` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/recursive_chunker.py:38` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/semantic_chunker.py:48` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/sentence_chunker.py:18` |
| `chunk_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/token_based_chunker.py:70` |
| `clean_chunk` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/base_chunker.py:27` |
| `create_chunker` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py:38` |
| `get_available_strategies` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py:77` |
| `register_chunker` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/chunkers/chunker_factory.py:65` |

### `src/reinvention_ai_enterprise_memory/core/orchestrators`

_16 symbol(s); 16 documented (100% (16/16))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `BatchIngestionOrchestrator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:20` |
| `IngestionOrchestrator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:29` |
| `cache_batch_metadata` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:75` |
| `cache_ingestion_metadata` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:177` |
| `emit_batch_ingestion_events` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:36` |
| `emit_ingestion_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:129` |
| `get_batch_ingestion_orchestrator` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:192` |
| `get_batch_status_from_cache` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:125` |
| `get_ingestion_orchestrator` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:467` |
| `get_ingestion_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:457` |
| `process_document_sync` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:230` |
| `store_embeddings_to_milvus` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:302` |
| `store_raw_data_to_postgres` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:360` |
| `update_batch_status_in_cache` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/batch_ingestion_orchestrator.py:149` |
| `update_ingestion_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:418` |
| `upload_document_to_backend` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/orchestrators/ingestion_orchestrator.py:68` |

### `src/reinvention_ai_enterprise_memory/core/parsers`

_41 symbol(s); 38 documented (92% (38/41))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `parse` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/parsers/tesseract_parser.py:33` |
| `supports_file_type` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/parsers/bpmn_parser.py:117` |
| `supports_file_type` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/parsers/tesseract_parser.py:88` |
| `BPMNDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/bpmn_parser.py:17` |
| `BaseDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/base_parser.py:6` |
| `ContentFormat` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:29` |
| `DocumentParserFactory` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:14` |
| `DocumentType` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:10` |
| `DocumentTypeDetector` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:37` |
| `ExcelDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/excel_parser.py:10` |
| `FitzDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/fitz_parser.py:14` |
| `HTMLDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/html_parser.py:20` |
| `ImageVisionParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/image_vision_parser.py:12` |
| `MultimodalDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/multimodal_parser.py:14` |
| `PowerPointDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/powerpoint_parser.py:17` |
| `TesseractDocumentParser` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/tesseract_parser.py:24` |
| `create_parser` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:61` |
| `detect_document_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:106` |
| `extract_images_metadata` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/powerpoint_parser.py:444` |
| `extract_metadata` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/html_parser.py:579` |
| `get_available_strategies` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:115` |
| `get_file_extension` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/base_parser.py:43` |
| `get_parser_for_file` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:125` |
| `get_supported_formats` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:342` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/base_parser.py:12` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/bpmn_parser.py:68` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/excel_parser.py:19` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/fitz_parser.py:49` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/html_parser.py:78` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/image_vision_parser.py:81` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/multimodal_parser.py:66` |
| `parse` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/powerpoint_parser.py:70` |
| `recommend_parser_strategy` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/document_type_detector.py:287` |
| `register_parser` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/parser_factory.py:92` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/base_parser.py:30` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/excel_parser.py:92` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/fitz_parser.py:165` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/html_parser.py:566` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/image_vision_parser.py:169` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/multimodal_parser.py:277` |
| `supports_file_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/parsers/powerpoint_parser.py:431` |

### `src/reinvention_ai_enterprise_memory/core/processors`

_11 symbol(s); 11 documented (100% (11/11))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `DocumentProcessor` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:21` |
| `ETLProcessor` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:135` |
| `LiteLLMEmbeddingService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py:15` |
| `TopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:102` |
| `format_response` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:241` |
| `generate_embedding` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py:628` |
| `generate_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py:276` |
| `generate_llm_response` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/litellm_embedding.py:642` |
| `perform_topic_modeling` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:105` |
| `process_document` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:141` |
| `read_document_from_bytes` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/processors/document_processor.py:24` |

### `src/reinvention_ai_enterprise_memory/core/ranking`

_8 symbol(s); 8 documented (100% (8/8))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `BM25HybridScore` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:262` |
| `BM25Ranker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:16` |
| `add_documents` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:49` |
| `clear` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:250` |
| `combine_scores` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:268` |
| `get_top_k` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:200` |
| `merge_results` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:307` |
| `rank` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/ranking/bm25_ranker.py:114` |

### `src/reinvention_ai_enterprise_memory/core/topic_modelers`

_19 symbol(s); 19 documented (100% (19/19))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `BERTopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/bertopic_modeler.py:14` |
| `BaseTopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/base_topic_modeler.py:10` |
| `KMeansTopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/kmeans_modeler.py:15` |
| `LDATopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/lda_modeler.py:14` |
| `NoTopicModeler` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/no_topic_modeler.py:14` |
| `TopicModelerFactory` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py:18` |
| `create_modeler` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py:28` |
| `fit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/base_topic_modeler.py:13` |
| `fit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/bertopic_modeler.py:41` |
| `fit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/kmeans_modeler.py:36` |
| `fit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/lda_modeler.py:35` |
| `fit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/no_topic_modeler.py:17` |
| `get_available_strategies` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py:68` |
| `get_topics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/base_topic_modeler.py:27` |
| `get_topics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/bertopic_modeler.py:97` |
| `get_topics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/kmeans_modeler.py:76` |
| `get_topics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/lda_modeler.py:80` |
| `get_topics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/no_topic_modeler.py:36` |
| `register_modeler` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py:56` |

### `src/reinvention_ai_enterprise_memory/core/vectorstores`

_52 symbol(s); 48 documented (92% (48/52))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `hybrid_search` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py:550` |
| `search` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py:293` |
| `search_bm25` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py:435` |
| `search_bm25_with_filters` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py:499` |
| `AWSManagedPostgresVectorAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:27` |
| `MilvusBM25SearchAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_bm25_search.py:15` |
| `MilvusVectorAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:20` |
| `PostgresVectorAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:18` |
| `VectorStoreAdapter` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/base_vector_store.py:10` |
| `VectorStoreFactory` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py:24` |
| `VectorStoreFactory` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py:17` |
| `check_ingestion_exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:102` |
| `check_ingestion_exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:33` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:626` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/base_vector_store.py:53` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:611` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:369` |
| `create_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py:34` |
| `create_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py:27` |
| `get_available_strategies` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py:74` |
| `get_available_strategies` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py:67` |
| `get_latest_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:125` |
| `get_latest_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:58` |
| `get_table_name` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:79` |
| `insert_chunk` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:249` |
| `insert_chunk` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:185` |
| `insert_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:148` |
| `insert_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:81` |
| `mark_previous_chunks_old` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:525` |
| `mark_previous_chunks_old` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:565` |
| `mark_previous_versions_not_latest` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:373` |
| `mark_previous_versions_not_latest` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:304` |
| `register_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_adapter.py:62` |
| `register_adapter` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/vector_store_factory.py:55` |
| `search_similar` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:401` |
| `search_similar` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/base_vector_store.py:33` |
| `search_similar` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:364` |
| `search_similar` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:340` |
| `search_similar_chunks` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:428` |
| `search_similar_chunks` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:431` |
| `select_chunks` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:278` |
| `select_chunks` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:214` |
| `select_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:208` |
| `select_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:147` |
| `store_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:319` |
| `store_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/base_vector_store.py:13` |
| `store_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:178` |
| `store_embeddings` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:252` |
| `update_ingestion_is_latest` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:180` |
| `update_ingestion_is_latest` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/postgres_vector_adapter.py:111` |
| `update_latest_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/aws_managed_postgres_vector_adapter.py:570` |
| `update_latest_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/core/vectorstores/milvus_vector_adapter.py:585` |

### `src/reinvention_ai_enterprise_memory/jobs`

_1 symbol(s); 0 documented (0% (0/1))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `main` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/jobs/purge_runner.py:17` |

### `src/reinvention_ai_enterprise_memory/middleware`

_7 symbol(s); 2 documented (28% (2/7))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `MethodOneEventLoggingMiddleware` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:324` |
| `ProjectManagementEventLoggingMiddleware` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:274` |
| `dispatch` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:278` |
| `dispatch` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:328` |
| `receive` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:176` |
| `RequestResponseLoggingMiddleware` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:32` |
| `dispatch` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py:143` |

### `src/reinvention_ai_enterprise_memory/models`

_21 symbol(s); 16 documented (76% (16/21))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `Config` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/models/ingestion.py:44` |
| `Config` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/models/ingestion.py:85` |
| `Config` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/models/ingestion.py:166` |
| `Config` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/models/ingestion.py:229` |
| `Config` | `class` | ❌ no | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:74` |
| `ArcEntity` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:8` |
| `ChunkResult` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/retrieval.py:111` |
| `DocumentInfo` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:58` |
| `FilterCriteria` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/retrieval.py:15` |
| `IngestionResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:139` |
| `IngestionStatus` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:13` |
| `IngestionStatusResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:207` |
| `PipelineMetadata` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/arc_retrieval.py:29` |
| `PresignedUrlResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:21` |
| `ProjectErrorResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/project.py:62` |
| `ProjectInitRequest` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/project.py:10` |
| `ProjectInitResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/project.py:46` |
| `RetrievalRequest` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/retrieval.py:29` |
| `RetrievalResponse` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/retrieval.py:137` |
| `TenantConfig` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:9` |
| `calculate_batch_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/models/ingestion.py:107` |

### `src/reinvention_ai_enterprise_memory/repositories`

_36 symbol(s); 36 documented (100% (36/36))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `IngestionRepository` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:20` |
| `ProjectRepository` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:27` |
| `TenantConfigRepository` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py:24` |
| `check_duplicate_project` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:302` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1446` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:415` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py:364` |
| `create_document_version_record` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1288` |
| `create_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:347` |
| `create_ingestion_record` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:759` |
| `create_project` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:117` |
| `create_table_if_not_exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:26` |
| `create_tenant_config` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py:199` |
| `document_exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:275` |
| `get_active_projects_older_than` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:259` |
| `get_batch_status_from_db` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:852` |
| `get_collection_name_by_project_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:336` |
| `get_document_by_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1197` |
| `get_documents_by_ingestion_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:497` |
| `get_embedding_dimension_by_project_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:363` |
| `get_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:445` |
| `get_latest_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:200` |
| `get_project_by_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:208` |
| `get_projects_by_tenant` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:229` |
| `get_tenant_config` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py:113` |
| `ingestion_series_exists` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:240` |
| `mark_document_versions_non_latest` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1236` |
| `mark_previous_versions_old` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:306` |
| `mark_project_purged` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/project_repository.py:280` |
| `rollback_to_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:612` |
| `touch_ingestion_versions` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1062` |
| `update_document_version_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1373` |
| `update_ingestion_status_simple` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:993` |
| `update_kafka_published` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:1146` |
| `update_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py:536` |
| `update_tenant_config` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py:279` |

### `src/reinvention_ai_enterprise_memory/services`

_48 symbol(s); 42 documented (87% (42/48))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `close` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/purge_service.py:570` |
| `generate_answer` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/llm_answer_service.py:159` |
| `generate_arc_answer` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/llm_answer_service.py:183` |
| `rerank_chunks` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/llm_rerank_service.py:88` |
| `run_project_init_purge_once` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/purge_service.py:155` |
| `run_purge_once` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/services/purge_service.py:36` |
| `BatchIngestionService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py:43` |
| `DocumentVersionService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/document_version_service.py:15` |
| `IngestionService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:34` |
| `KafkaConsumerService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:54` |
| `LLMAnswerService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/llm_answer_service.py:15` |
| `LLMRerankService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/llm_rerank_service.py:17` |
| `MethodOneSASelectionService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/method_one_selection_service.py:35` |
| `ProjectInitRollbackError` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/project_service.py:25` |
| `ProjectInitRuntimeRollbackError` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/project_service.py:33` |
| `ProjectService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/project_service.py:41` |
| `PurgeService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/purge_service.py:27` |
| `RedisCacheService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:26` |
| `RetrievalService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/retrieval_service.py:25` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py:954` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:638` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/project_service.py:290` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:327` |
| `close` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/retrieval_service.py:172` |
| `create_ingestion_record` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:55` |
| `delete` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:204` |
| `delete_by_pattern` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:231` |
| `finalize_document_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/document_version_service.py:302` |
| `get` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:127` |
| `get_batch_ingestion_service` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py:964` |
| `get_batch_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py:909` |
| `get_ingestion_status` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:242` |
| `get_redis_cache_service` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:341` |
| `health_check` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:284` |
| `ingest_batch` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/batch_ingestion_service.py:84` |
| `initialize` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:94` |
| `initialize_project` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/project_service.py:105` |
| `main` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:814` |
| `prepare_batch_for_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/document_version_service.py:27` |
| `prepare_document_for_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/document_version_service.py:87` |
| `process_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:151` |
| `process_ingestion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:454` |
| `process_with_retry` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:580` |
| `run` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:704` |
| `search` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/retrieval_service.py:31` |
| `select_sa` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/method_one_selection_service.py:143` |
| `set` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/redis_cache_service.py:162` |
| `shutdown` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/kafka_consumer_service.py:793` |

### `src/reinvention_ai_enterprise_memory/services/arc`

_12 symbol(s); 12 documented (100% (12/12))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `Entity` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:29` |
| `RelevanceClassifierService` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/relevance_classifier_service.py:200` |
| `SelectionResult` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:42` |
| `build_companion_summary` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/companion_loader.py:288` |
| `classify` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/relevance_classifier_service.py:215` |
| `enforce_budget` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/companion_loader.py:232` |
| `identify_entities` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:51` |
| `load_companion` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/companion_loader.py:88` |
| `optimize_query` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/query_optimizer.py:16` |
| `run_arc_pipeline` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/pipeline.py:52` |
| `select_entities_llm` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/entity_selector.py:145` |
| `to_routing_target` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/services/arc/relevance_classifier_service.py:326` |

### `src/reinvention_ai_enterprise_memory/utils`

_130 symbol(s); 120 documented (92% (120/130))._

| Symbol | Kind | Has docstring? | Source |
|---|---|---|---|
| `build_chunk_result` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:56` |
| `emit_method_one_retrieval_completed_event` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1932` |
| `emit_method_one_retrieval_started_event` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1872` |
| `emit_method_one_sa_selected_event` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1897` |
| `emit_project_init_requested_event` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1653` |
| `emit_project_init_response_event` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1684` |
| `normalize_multiple_of_five` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:15` |
| `parse_metadata` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:42` |
| `safe_float_env` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:31` |
| `safe_int_env` | `function` | ❌ no | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:20` |
| `CacheMetrics` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:22` |
| `CacheMetricsTracker` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:98` |
| `CacheTimer` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:296` |
| `ExactDeduplicator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:19` |
| `HybridDeduplicator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:339` |
| `InputValidator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:12` |
| `LiteLLMTeamInfo` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/litellm_team_info.py:13` |
| `QueryNormalizer` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:19` |
| `SemanticDeduplicator` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:125` |
| `ZipIngestion` | `class` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/zip_ingestion.py:19` |
| `avg_cache_hit_latency` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:59` |
| `avg_cache_miss_latency` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:66` |
| `avg_retrieval_latency` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:73` |
| `build_event_context` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:119` |
| `cosine_similarity` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:138` |
| `create_validation_context` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py:156` |
| `deduplicate` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:51` |
| `deduplicate` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:170` |
| `deduplicate` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:364` |
| `elapsed_ms` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:317` |
| `emit_api_request_received_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:328` |
| `emit_api_response_sent_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:353` |
| `emit_arc_companion_loaded_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1321` |
| `emit_arc_companion_summarized_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1354` |
| `emit_arc_entity_identified_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1255` |
| `emit_arc_entity_selected_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1286` |
| `emit_arc_entity_selector_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1537` |
| `emit_arc_query_optimized_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1185` |
| `emit_arc_query_optimizer_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1499` |
| `emit_arc_result_packaged_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1385` |
| `emit_arc_vector_retrieved_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1218` |
| `emit_auth_token_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:382` |
| `emit_chunking_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:627` |
| `emit_document_parsing_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:557` |
| `emit_document_parsing_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:592` |
| `emit_embedding_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:660` |
| `emit_embedding_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:695` |
| `emit_embedding_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1613` |
| `emit_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:160` |
| `emit_ingestion_amendment_detected_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:837` |
| `emit_ingestion_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:728` |
| `emit_ingestion_custom_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:265` |
| `emit_ingestion_dlq_routed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:800` |
| `emit_ingestion_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:765` |
| `emit_kafka_event_consumed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:514` |
| `emit_kafka_event_published_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:440` |
| `emit_kafka_publish_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:477` |
| `emit_llm_answer_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1421` |
| `emit_llm_rerank_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1461` |
| `emit_method_one_sa_token_usage_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1575` |
| `emit_minio_upload_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:407` |
| `emit_retrieval_cache_hit_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:905` |
| `emit_retrieval_cache_miss_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:934` |
| `emit_retrieval_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1120` |
| `emit_retrieval_custom_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:870` |
| `emit_retrieval_deduplication_completed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:996` |
| `emit_retrieval_failed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1153` |
| `emit_retrieval_llm_summary_generated_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1058` |
| `emit_retrieval_reranking_executed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1027` |
| `emit_retrieval_result_cached_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:1089` |
| `emit_retrieval_vector_search_executed_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:961` |
| `emit_tenant_config_not_found_event` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:297` |
| `expand_and_validate_uploads` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/zip_ingestion.py:78` |
| `extract_bearer_token` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:58` |
| `extract_query_from_cache_key` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:179` |
| `extract_tracking_headers` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:33` |
| `generate_cache_key` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:86` |
| `get_all_tenant_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:248` |
| `get_cache_metrics_tracker` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:327` |
| `get_event_jwt_token` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:28` |
| `get_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:224` |
| `get_sa_plan` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/method_one_summaries.py:46` |
| `get_sa_summaries` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/method_one_summaries.py:18` |
| `get_sa_summary` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/method_one_summaries.py:38` |
| `get_team_info` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/litellm_team_info.py:30` |
| `get_tenant_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:233` |
| `hash_query` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:63` |
| `hit_rate` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:45` |
| `ingestion_id_or_default` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:219` |
| `is_zip_file` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/zip_ingestion.py:42` |
| `log_metrics_summary` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:283` |
| `miss_rate` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:52` |
| `normalize_query` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/query_normalizer.py:31` |
| `normalize_text` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/deduplication.py:22` |
| `record_cache_error` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:211` |
| `record_cache_hit` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:135` |
| `record_cache_invalidation` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:197` |
| `record_cache_miss` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:155` |
| `record_cache_set` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:184` |
| `reset_all_tenant_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:278` |
| `reset_event_jwt_token` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:23` |
| `reset_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:260` |
| `reset_tenant_metrics` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:265` |
| `resolve_collection_name` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/retrieval_utils.py:98` |
| `sanitize_for_logging` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:561` |
| `set_event_jwt_token` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/event_emitters.py:18` |
| `to_dict` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:80` |
| `total_requests` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:40` |
| `validate_chunking_strategy` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:613` |
| `validate_classification_context` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:132` |
| `validate_file_extension` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:515` |
| `validate_file_size` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:492` |
| `validate_filename` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:441` |
| `validate_ingestion_headers` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py:128` |
| `validate_ingestion_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:205` |
| `validate_language` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:172` |
| `validate_optional_headers` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py:71` |
| `validate_optional_identifier` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:333` |
| `validate_product_caller` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:403` |
| `validate_retrieval_headers` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py:141` |
| `validate_retrieval_method` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:585` |
| `validate_search_query` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:266` |
| `validate_source_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:368` |
| `validate_tenant_headers` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validation_dependencies.py:15` |
| `validate_tenant_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:97` |
| `validate_top_k` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:651` |
| `validate_topic_modeling_strategy` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:704` |
| `validate_trace_id` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:300` |
| `validate_vector_store_type` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:676` |
| `validate_version` | `function` | ✅ yes | `src/reinvention_ai_enterprise_memory/utils/validator.py:238` |
