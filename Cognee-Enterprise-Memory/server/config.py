"""Environment-driven settings for the Enterprise Memory service.

Reads everything from process env (loaded from .env if present). The
service connects DIRECTLY to upstream Cognee — no proxy hop.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # This service
    host: str = os.getenv("EM_HOST", "0.0.0.0")
    port: int = _int("EM_PORT", 8095)
    log_level: str = os.getenv("EM_LOG_LEVEL", "INFO")

    # Pluggable memory backend — see server/backends/__init__.py registry
    memory_backend: str = os.getenv("EM_MEMORY_BACKEND", "cognee")

    # Local metadata store (Postgres — same instance + DB as upstream Cognee).
    # We live inside cognee_db but in a DEDICATED schema (default: em) so we
    # never collide with Cognee's tables or Alembic migrations.
    local_db_dsn: str = os.getenv(
        "EM_DB_DSN",
        "postgresql://postgres:postgres123@localhost:5432/cognee_db",
    )
    local_db_schema: str = os.getenv("EM_DB_SCHEMA", "em")
    local_db_pool_max: int = _int("EM_DB_POOL_MAX", 10)
    local_db_command_timeout: int = _int("EM_DB_COMMAND_TIMEOUT", 30)

    # Upstream Cognee
    upstream_url: str = os.getenv("COGNEE_UPSTREAM_URL", "http://localhost:8091").rstrip("/")
    upstream_timeout: int = _int("COGNEE_UPSTREAM_TIMEOUT", 120)
    upstream_max_connections: int = _int("COGNEE_UPSTREAM_MAX_CONNECTIONS", 50)
    upstream_max_keepalive: int = _int("COGNEE_UPSTREAM_MAX_KEEPALIVE_CONNECTIONS", 10)

    # Upstream paths
    upstream_add_path: str = os.getenv("COGNEE_UPSTREAM_ADD_PATH", "/api/v1/add")
    upstream_cognify_path: str = os.getenv("COGNEE_UPSTREAM_COGNIFY_PATH", "/api/v1/cognify")
    upstream_improve_path: str = os.getenv("COGNEE_UPSTREAM_IMPROVE_PATH", "/api/v1/improve")
    run_improve_after_cognify: bool = os.getenv("EM_RUN_IMPROVE_AFTER_COGNIFY", "true").lower() == "true"
    upstream_datasets_path: str = os.getenv("COGNEE_UPSTREAM_DATASETS_PATH", "/api/v1/datasets")
    upstream_visualize_path: str = os.getenv("COGNEE_UPSTREAM_VISUALIZE_PATH", "/api/v1/visualize")
    upstream_delete_dataset_path: str = os.getenv(
        "COGNEE_UPSTREAM_DELETE_DATASET_PATH", "/api/v1/datasets/{dataset_id}"
    )
    upstream_login_path: str = os.getenv("COGNEE_UPSTREAM_AUTH_LOGIN_PATH", "/api/v1/auth/login")
    upstream_register_path: str = os.getenv("COGNEE_UPSTREAM_AUTH_REGISTER_PATH", "/api/v1/auth/register")
    # Ontology upload/delete on upstream. Confirm exact path from Cognee router source.
    upstream_search_path: str = os.getenv("COGNEE_UPSTREAM_SEARCH_PATH", "/api/v1/search")
    upstream_ontology_path: str = os.getenv("COGNEE_UPSTREAM_ONTOLOGY_PATH", "/api/v1/ontologies")
    upstream_ontology_file_field: str = os.getenv("COGNEE_UPSTREAM_ONTOLOGY_FILE_FIELD", "ontology_file")
    upstream_ontology_key_field: str = os.getenv("COGNEE_UPSTREAM_ONTOLOGY_KEY_FIELD", "ontology_key")
    # Field name cognify accepts for ontology keys list.
    upstream_cognify_ontology_field: str = os.getenv("COGNEE_UPSTREAM_COGNIFY_ONTOLOGY_FIELD", "ontology_file_paths")

    # Upstream multipart / payload field names
    add_file_field: str = os.getenv("COGNEE_UPSTREAM_ADD_FILE_FIELD", "data")
    add_dataset_param: str = os.getenv("COGNEE_UPSTREAM_ADD_DATASET_PARAM", "datasetName")
    dataset_field: str = os.getenv("COGNEE_UPSTREAM_DATASET_FIELD", "datasets")

    # Upstream service-account credentials (auto-registered on first use)
    upstream_email: str = os.getenv(
        "COGNEE_UPSTREAM_AUTH_EMAIL", "enterprise_memory@cognee.example.com"
    )
    upstream_password: str = os.getenv(
        "COGNEE_UPSTREAM_AUTH_PASSWORD", "enterprise_memory_password_change_me"
    )
    upstream_static_token: str = os.getenv("COGNEE_UPSTREAM_TOKEN", "")

    # MinIO — ontology file storage (cloud-native, independent of upstream pod lifecycle)
    minio_endpoint: str = os.getenv("MINIO_ENDPOINT", "localhost:9000")
    minio_access_key: str = os.getenv("MINIO_ACCESS_KEY", "")
    minio_secret_key: str = os.getenv("MINIO_SECRET_KEY", "")
    minio_use_ssl: bool = os.getenv("MINIO_USE_SSL", "false").lower() == "true"
    minio_bucket_ontologies: str = os.getenv("MINIO_BUCKET_ONTOLOGIES", "enterprise-memory-ontologies")

    # Retry
    retry_attempts: int = _int("COGNEE_UPSTREAM_RETRY_ATTEMPTS", 3)
    retry_backoff_base_ms: int = _int("COGNEE_UPSTREAM_RETRY_BACKOFF_BASE_MS", 150)
    retry_max_backoff_ms: int = _int("COGNEE_UPSTREAM_RETRY_MAX_BACKOFF_MS", 5000)

    # Concurrency.
    # NOTE: multi-worker (>1) requires moving the local JSON store to SQLite
    # and sharing the upstream JWT cache; keep default 1 until then.
    uvicorn_workers: int = _int("EM_UVICORN_WORKERS", 1)
    uvicorn_keep_alive: int = _int("EM_UVICORN_KEEP_ALIVE", 120)
    anyio_threads: int = _int("EM_ANYIO_THREADS", 64)

    # App-level rate limiting (sliding-window per client IP) + global concurrency cap.
    # Set rate_limit_enabled=false to disable entirely.
    rate_limit_enabled: bool = os.getenv("EM_RATE_LIMIT_ENABLED", "true").lower() == "true"
    rate_limit_per_minute: int = _int("EM_RATE_LIMIT_PER_MINUTE", 120)
    rate_limit_max_concurrent: int = _int("EM_RATE_LIMIT_MAX_CONCURRENT", 32)
    rate_limit_retry_after_seconds: int = _int("EM_RATE_LIMIT_RETRY_AFTER_SECONDS", 30)


settings = Settings()
