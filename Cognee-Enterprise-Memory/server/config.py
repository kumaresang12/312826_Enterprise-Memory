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


def _csv(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Parse a comma-separated env var into a tuple (frozen-dataclass safe)."""
    raw = os.getenv(name)
    if not raw:
        return default
    parts = tuple(p.strip().lower() for p in raw.split(",") if p.strip())
    return parts or default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() == "true"


@dataclass(frozen=True)
class Settings:
    # This service
    host: str = os.getenv("EM_HOST", "0.0.0.0")
    port: int = _int("EM_PORT", 8095)
    log_level: str = os.getenv("EM_LOG_LEVEL", "INFO")

    # Request auth shim (shared package under src/reinvention_ai_auth_shim)
    auth_shim_enabled: bool = _bool("EM_AUTH_SHIM_ENABLED", True)
    auth_shim_exempt_paths: tuple[str, ...] = _csv(
        "EM_AUTH_SHIM_EXEMPT_PATHS",
        (
            "/",
            "/health",
            "/docs",
            "/docs/oauth2-redirect",
            "/openapi.json",
            "/redoc",
            "/static",
        ),
    )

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

    # Fernet key (urlsafe-base64, 32 bytes) used to encrypt connector secrets
    # (API key/token, MCP auth token) at rest in em_knowledge. Generate with:
    #   python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
    # When empty, connector-secret writes fail closed (we never store plaintext).
    secret_encryption_key: str = os.getenv("EM_SECRET_ENCRYPTION_KEY", "")

    # Upstream Cognee
    upstream_url: str = os.getenv("COGNEE_UPSTREAM_URL", "http://localhost:8091").rstrip("/")
    upstream_timeout: int = _int("COGNEE_UPSTREAM_TIMEOUT", 120)
    upstream_max_connections: int = _int("COGNEE_UPSTREAM_MAX_CONNECTIONS", 50)
    upstream_max_keepalive: int = _int("COGNEE_UPSTREAM_MAX_KEEPALIVE_CONNECTIONS", 10)

    # Upstream paths
    upstream_add_path: str = os.getenv("COGNEE_UPSTREAM_ADD_PATH", "/api/v1/add")
    upstream_cognify_path: str = os.getenv("COGNEE_UPSTREAM_COGNIFY_PATH", "/api/v1/cognify")
    upstream_improve_path: str = os.getenv("COGNEE_UPSTREAM_IMPROVE_PATH", "/api/v1/improve")
    upstream_search_path: str = os.getenv("COGNEE_UPSTREAM_SEARCH_PATH", "/api/v1/search")
    run_improve_after_cognify: bool = os.getenv("EM_RUN_IMPROVE_AFTER_COGNIFY", "true").lower() == "true"
    upstream_datasets_path: str = os.getenv("COGNEE_UPSTREAM_DATASETS_PATH", "/api/v1/datasets")
    upstream_visualize_path: str = os.getenv("COGNEE_UPSTREAM_VISUALIZE_PATH", "/api/v1/visualize")
    upstream_delete_dataset_path: str = os.getenv(
        "COGNEE_UPSTREAM_DELETE_DATASET_PATH", "/api/v1/datasets/{dataset_id}"
    )
    upstream_login_path: str = os.getenv("COGNEE_UPSTREAM_AUTH_LOGIN_PATH", "/api/v1/auth/login")
    upstream_register_path: str = os.getenv("COGNEE_UPSTREAM_AUTH_REGISTER_PATH", "/api/v1/auth/register")
    # Structural code-graph wrapper endpoint (mounted on the upstream
    # cognee server by run_upstream_cognee.py). EM POSTs node/edge JSON
    # here; the upstream side rebuilds cognee DataPoints + add_data_points.
    upstream_code_datapoints_path: str = os.getenv(
        "COGNEE_UPSTREAM_CODE_DATAPOINTS_PATH", "/api/v1/code/datapoints"
    )
    upstream_code_impact_path: str = os.getenv(
        "COGNEE_UPSTREAM_CODE_IMPACT_PATH", "/api/v1/code/impact"
    )
    upstream_code_fix_plan_path: str = os.getenv(
        "COGNEE_UPSTREAM_CODE_FIX_PLAN_PATH", "/api/v1/code/fix-plan"
    )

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

    # Completion notifications (codify/cognify terminal states).
    notifications_enabled: bool = _bool("EM_NOTIFICATIONS_ENABLED", True)
    notification_publish_url: str = os.getenv(
        "EM_NOTIFICATION_PUBLISH_URL",
        "https://dev01.riai-le.accenture.com/riai/notification-service/api/v1/notifications/publish",
    )
    notification_timeout_seconds: int = _int("EM_NOTIFICATION_TIMEOUT_SECONDS", 10)
    notification_source_product: str = os.getenv("EM_NOTIFICATION_SOURCE_PRODUCT", "tools")
    notification_org_id: str = os.getenv("EM_NOTIFICATION_ORG_ID", os.getenv("KEYCLOAK_REALM", "riai-sec"))
    notification_org_name: str = os.getenv("EM_NOTIFICATION_ORG_NAME", "riai-sec")

    # ── Code-repo ingestion (server/code/) ──────────────────────────
    # Pure-Python clone + walk + tree-sitter parse, then proxied to the
    # upstream cognee server. Hard caps keep a runaway clone from
    # flooding the graph store. ``code_clone_root``/``code_github_token``
    # are empty by default (OS temp dir / anonymous clone).
    code_max_files: int = _int("EM_CODE_MAX_FILES", 5000)
    code_max_file_bytes: int = _int("EM_CODE_MAX_FILE_BYTES", 200 * 1024)
    code_default_languages: tuple[str, ...] = _csv(
        "EM_CODE_DEFAULT_LANGUAGES", ("py", "js", "jsx", "ts", "tsx", "java")
    )
    # /repos (text path): how many files per upstream /add multipart POST.
    code_upload_batch_size: int = _int("EM_CODE_UPLOAD_BATCH_SIZE", 50)
    # /codify (structural path): how many nodes/edges per add_data_points
    # batch (upstream chunks at this size to avoid Ladybug CSR assertions).
    code_write_batch_size: int = _int("EM_CODE_WRITE_BATCH_SIZE", 500)
    code_clone_root: str = os.getenv("EM_CODE_CLONE_ROOT", "")
    code_github_token: str = os.getenv("EM_CODE_GITHUB_TOKEN", "")

settings = Settings()
