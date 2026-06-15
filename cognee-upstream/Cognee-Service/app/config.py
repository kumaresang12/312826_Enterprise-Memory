"""Cognee Service configuration (env-driven).

Mirrors the LiteLLM-proxy pattern: this service is a thin HTTP
**proxy** in front of an upstream Cognee server. Every operational
concern (host/port, upstream URL + auth, request limits, NFR toggles)
is a single env var so the service can be tuned without code changes.

All env keys are prefixed with ``COGNEE_`` so they coexist cleanly
with the Cognee SDK envs (``LLM_API_KEY``, ``EMBEDDING_*``, etc.) that
the **upstream** Cognee server consumes — not this proxy.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # ── Server (this proxy) ─────────────────────────────────────────────
    service_name: str = "cognee-service"
    service_host: str = "0.0.0.0"
    service_port: int = 8090
    log_level: str = "INFO"

    # Uvicorn worker process count when this service is launched as a
    # script (``python -m app.main``). Has no effect when launched via
    # ``uvicorn app.main:app --workers N`` — uvicorn's CLI flag wins.
    # Each worker is an independent process with its own JWT cache and
    # connection pool. Cognee accepts the same service-account JWT from
    # all of them, so increasing this is the simplest way to use more
    # CPU cores. Recommended: ``2 * cores + 1`` on Linux, ``cores`` on
    # Windows (multiprocessing spawn is heavier there).
    service_workers: int = 1

    # ── Upstream Cognee server ──────────────────────────────────────────
    # The upstream ``python -m cognee.api.client`` process (Cognee 1.1).
    # This proxy forwards every call to it. Storage backends (SQLite /
    # LanceDB / KuzuDB / pgvector / Neo4j / …) are configured on the
    # upstream Cognee process via ITS own env vars, not here.
    upstream_url: str = "http://localhost:8091"
    upstream_token: str = ""
    upstream_timeout: int = 120

    # ── HTTP connection pooling (proxy → upstream) ──────────────────────
    # The forwarder uses a single, long-lived ``httpx.AsyncClient`` per
    # worker process and reuses TCP/TLS connections across all requests.
    # These knobs cap egress concurrency from a single proxy worker
    # toward upstream cognee and control how many keep-alive sockets
    # stay warm between calls.
    #
    # Sizing rule of thumb:
    #   * ``max_connections`` ≥ peak concurrent requests this worker
    #     will issue to upstream. Default 100 covers a busy worker.
    #   * ``max_keepalive_connections`` ≈ steady-state RPS × p95-latency
    #     seconds, capped by max_connections. Default 20 is comfortable
    #     for a few req/s with sub-second p95.
    #
    # If you see "ConnectionPoolFull" warnings in logs, raise
    # ``max_connections``. If upstream cognee complains about too many
    # FDs, lower it.
    upstream_max_connections: int = 100
    upstream_max_keepalive_connections: int = 20

    # ── Transient-error retries (proxy → upstream) ──────────────────────
    # The forwarder retries calls that fail with a known-transient
    # status code (408 / 502 / 503 / 504) or a transport-level
    # exception (ConnectError, ReadTimeout, RemoteProtocolError, …)
    # using exponential backoff with jitter. This converts most
    # cognee-restart / kuzu-lock / momentary network blips into an
    # invisible slowdown rather than a user-visible 502.
    #
    # NOT retried:
    #   * 2xx / 3xx              — done.
    #   * 4xx (except 408)       — caller's fault; retry won't help.
    #   * 401                    — handled separately via JWT refresh
    #                              (one attempt, no backoff — different
    #                              concern: credential, not transport).
    #   * 429                    — would amplify load on a rate-limited
    #                              upstream; let IH back off instead.
    #   * 500                    — could be a real bug; only retry the
    #                              explicit "transient infra" 5xx codes.
    #
    # Sizing:
    #   * ``attempts`` is the TOTAL count (1 initial + N-1 retries).
    #   * Per-retry delay grows ``base_ms × 2^attempt`` capped at
    #     ``max_backoff_ms`` then jittered ±50%.
    #   * Default 3 attempts × ~100ms base ≈ up to ~1s worst-case
    #     extra latency for a fully-transient failure — invisible
    #     under normal load, visible only when something is actually
    #     wrong upstream.
    upstream_retry_attempts: int = 3
    upstream_retry_backoff_base_ms: int = 100
    upstream_retry_max_backoff_ms: int = 5000

    # Endpoint paths on the upstream server. Defaults follow Cognee's
    # canonical layout. If you run a Cognee build that uses different
    # paths, override here without touching the forwarder code.
    upstream_add_path: str = "/api/v1/add"
    upstream_cognify_path: str = "/api/v1/cognify"
    upstream_search_path: str = "/api/v1/search"
    upstream_datasets_path: str = "/api/v1/datasets"
    # Cognee's graph-visualisation endpoint. Returns a self-contained
    # interactive HTML page (d3-based) rendered server-side from the
    # dataset's knowledge graph. Takes a ``dataset_id`` (UUID) query
    # param — we resolve name → UUID in the proxy so callers can keep
    # using human-readable dataset names end-to-end.
    upstream_visualize_path: str = "/api/v1/visualize"

    # Field names used by the upstream API. Different Cognee versions
    # use different multipart field names ("data" vs "files") and
    # different dataset parameter names. Pinned defaults; override if
    # your Cognee build diverges.
    upstream_add_file_field: str = "data"
    upstream_add_dataset_param: str = "datasetName"
    upstream_dataset_field: str = "datasets"

    # ── Upstream Cognee auth (fastapi-users JWT) ────────────────────────
    # Cognee 1.1 forces ``REQUIRE_AUTHENTICATION=true`` whenever
    # ``ENABLE_BACKEND_ACCESS_CONTROL=true`` — which is the only mode
    # in which Cognee actually scopes vector + graph queries by
    # dataset. So to get strict dataset isolation we MUST authenticate
    # every upstream call. These settings configure the single service
    # account this proxy uses against upstream.
    #
    # The user is created on-demand: the first time the proxy needs a
    # token it tries to log in; if login fails it POSTs to the
    # public ``/api/v1/auth/register`` endpoint with these credentials
    # and then logs in. Idempotent — re-registering an existing user
    # returns 400, which we silently ignore.
    #
    # Defaults are dev-only placeholders. CHANGE THESE in any
    # multi-tenant or production deployment.
    #
    # NOTE on the email domain: fastapi-users validates emails with
    # pydantic's EmailStr (backed by email-validator). The validator
    # enforces TWO constraints we must not violate:
    #   1. The domain must contain a dot (single-label hosts like
    #      ``foo@local`` → ``REGISTER_INVALID_EMAIL``).
    #   2. The domain must NOT be in email-validator's
    #      ``SPECIAL_USE_DOMAIN_NAMES`` reserved list
    #      (``.local``, ``.localhost``, ``.invalid``, ``.test``,
    #      ``.onion``, ``.arpa``) — so e.g. ``foo@cognee.local``
    #      ALSO fails with the same 400.
    # ``example.com`` is RFC 2606's documentation domain. Pydantic's
    # ``EmailStr`` accepts it (``check_deliverability=False``, so no
    # DNS lookup) and email-validator explicitly does NOT block it.
    # This is the safest choice for an internal service-account email.
    upstream_auth_email: str = "cognee_service@cognee.example.com"
    upstream_auth_password: str = "cognee_service_password_change_me"
    upstream_auth_login_path: str = "/api/v1/auth/login"
    upstream_auth_register_path: str = "/api/v1/auth/register"

    # ── Auth (NFR slot — off by default) ────────────────────────────────
    # When auth_enabled=true, every request **into this proxy** must
    # carry ``Authorization: Bearer <auth_token>``. Independent of the
    # upstream token forwarded to Cognee.
    auth_enabled: bool = False
    auth_token: str = ""

    # ── Throttling (NFR slot — off by default) ──────────────────────────
    # Token-bucket per client IP. POC-safe in-memory store; replace with
    # Redis for multi-instance deployments.
    throttle_enabled: bool = False
    throttle_rps: int = 20
    throttle_burst: int = 40

    # ── Request limits ──────────────────────────────────────────────────
    max_upload_mb: int = 50
    request_timeout_seconds: int = 120

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_prefix = "COGNEE_"
        extra = "ignore"


settings = Settings()
