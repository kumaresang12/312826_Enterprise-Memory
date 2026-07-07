# Environment — code-analyser-repo-dtzxi3xl

**39 environment variable(s)** documented from settings-class fields, runtime `os.getenv` / `process.env` reads, and `.env.example`-family files.

Each row aggregates every source we found for the variable: the settings-class field (when one exists, with its declared type / default / required / secret flags) and the call-site citations.

| Variable | Type | Default | Required | Secret | Settings class | Citations |
|---|---|---|---|---|---|---|
| `CHUNKING_STRATEGY` | `str` | `"paragraph"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:34` |
| `CHUNK_OVERLAP` | `Optional[int]` | `50` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:36` |
| `CLASSIFICATION_CONTEXT` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:12` |
| `DOCUMENT_PARSER` | `str` | `"fitz"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:48` |
| `EMBEDDING_BATCH_SIZE` | `Optional[int]` | `128` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:26` |
| `EMBEDDING_MAX_TEXT_CHARS` | `Optional[int]` | `20000` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:27` |
| `EMBEDDING_MODEL_ID` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:18` |
| `EMBEDDING_REQUEST_CONNECT_TIMEOUT` | `Optional[int]` | `10` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:28` |
| `EMBEDDING_REQUEST_READ_TIMEOUT` | `Optional[int]` | `120` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:29` |
| `EMBEDDING_REQUEST_TIMEOUT_RETRIES` | `Optional[int]` | `2` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:30` |
| `GENERATE_PRESIGNED_URL` | `bool` | `False` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:68` |
| `IS_ACTIVE` | `bool` | `True` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:72` |
| `KAFKA_BOOTSTRAP_SERVERS` | `str` | `os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")` |   |   | `event-library/src/event_library/config.py::Settings` | `event-library/src/event_library/config.py:6` |
| `KAFKA_TOPIC_PREFIX` | `str` | `"events"` |   |   | `event-library/src/event_library/config.py::Settings` | `event-library/src/event_library/config.py:7` |
| `LANGUAGE` | `str` | `"en"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:65` |
| `LITELLM_API_KEY` | `Optional[str]` | `***` |   | 🔒 | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:22` |
| `LITELLM_LLM_REQUEST_TIMEOUT` | `Optional[int]` | `60` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:31` |
| `LITELLM_MODE` | `str` | `"proxy"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:21` |
| `LITELLM_PROXY_URL` | `Optional[str]` | `None` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:23` |
| `LITELLM_TEAM_ID` | `Optional[str]` | `None` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:24` |
| `LITELLM_TEAM_KEY` | `Optional[str]` | `None` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:25` |
| `MAX_CHUNK_SIZE` | `Optional[int]` | `500` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:35` |
| `MIN_CHUNK_SIZE` | `Optional[int]` | `100` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:39` |
| `MIN_CLUSTER_SIZE` | `Optional[int]` | `5` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:45` |
| `MODEL_NAME` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:17` |
| `N_TOPICS` | `Optional[int]` | `10` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:44` |
| `PARAGRAPHS_PER_CHUNK` | `Optional[int]` | `5` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:37` |
| `PRESIGNED_URL_EXPIRY_MINUTES` | `Optional[int]` | `1440` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:69` |
| `REGION` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:14` |
| `RERANK_CHUNKS` | `bool` | `False` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:59` |
| `RETRIEVAL_MAX_INGESTION_IDS` | `int` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:60` |
| `RETRIEVAL_METHOD` | `str` | `"semantic"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:54` |
| `RETRIEVAL_MULTIPLICATION_FACTOR` | `float` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:55` |
| `SENTENCES_PER_CHUNK` | `Optional[int]` | `10` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:38` |
| `SIMILARITY_THRESHOLD` | `Optional[float]` | `0.3` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:40` |
| `TENANT_ID` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:11` |
| `TENANT_NAME` | `str` | _unset_ | ✓ |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:13` |
| `TOPIC_MODELING_STRATEGY` | `str` | `"bertopic"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:43` |
| `VECTOR_STORE_TYPE` | `str` | `"postgres"` |   |   | `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` | `src/reinvention_ai_enterprise_memory/models/tenant_config.py:51` |

## Settings classes

### `event-library/src/event_library/config.py::Settings` (pydantic_base_settings)

**2 field(s)** declared at `event-library/src/event_library/config.py:6`.

### `src/reinvention_ai_enterprise_memory/config/purge_configs.py::PurgeSettings` (dataclass)

**8 field(s)** declared at `src/reinvention_ai_enterprise_memory/config/purge_configs.py:66`.

### `src/reinvention_ai_enterprise_memory/models/tenant_config.py::TenantConfig` (pydantic_base_model)

**37 field(s)** declared at `src/reinvention_ai_enterprise_memory/models/tenant_config.py:11`.

