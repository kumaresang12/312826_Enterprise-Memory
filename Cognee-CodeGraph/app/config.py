"""Runtime configuration for Cognee-CodeGraph.

Settings load from environment + a sibling ``.env`` (in the service
folder, NOT the cognee venv root). Defaults are tuned for local dev —
port 8093 sits next to the other three cognee-stack services
(8090 = Cognee-Service, 8091 = upstream Cognee, 8092 =
Cognee-Migration).
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import Annotated


class Settings(BaseSettings):
    """Validated env-driven configuration."""

    # ── Service binding ────────────────────────────────────────────
    service_host: str = "0.0.0.0"
    service_port: int = 8093
    log_level: str = "INFO"

    # ── Service account ────────────────────────────────────────────
    # Datasets created here are owned by this user. MUST match
    # Cognee-Service's ``COGNEE_UPSTREAM_AUTH_EMAIL`` /
    # ``..._PASSWORD`` so ingests done here are immediately visible
    # to Cognee-Service's /datasets and /search routes without a
    # cross-account permission detour.
    service_email: str = "cognee_service@cognee.example.com"
    service_password: str = "change-me-in-prod"

    # ── Ingestion caps ─────────────────────────────────────────────
    # Hard ceilings to keep a runaway clone from filling the graph
    # store. A POC-grade repo (≈thousand files) sits well under
    # these; a 20k-file monorepo would be rejected with a clear error
    # rather than silently chewing through embeddings forever.
    max_files: int = 5000
    max_file_bytes: int = 200 * 1024
    max_symbols: int = 50_000

    # ── Languages ──────────────────────────────────────────────────
    # File-extension keys enabled by default. The IngestRequest can
    # override per call. ``py`` -> Python, ``js`` / ``jsx`` ->
    # JavaScript, ``ts`` / ``tsx`` -> TypeScript, ``java`` -> Java.
    #
    # ``NoDecode`` tells pydantic-settings 2.x to skip the implicit
    # JSON-decode of "complex" types when reading env / .env values.
    # Without it a value like ``py,js,jsx,ts,tsx,java`` triggers
    # ``json.loads("py,js,jsx,ts,tsx,java")`` and blows up before
    # the ``_split_languages`` validator below ever runs.
    default_languages: Annotated[List[str], NoDecode] = [
        "py", "js", "jsx", "ts", "tsx", "java",
    ]

    # ── Clone workspace ────────────────────────────────────────────
    # Override to point at e.g. a faster scratch disk. Empty means
    # "use the OS temp dir" — fine for POC.
    clone_root: str | None = None

    # Optional token for private-repo cloning. When set, the repo
    # loader rewrites HTTPS GitHub URLs to embed the token. Anonymous
    # cloning is used otherwise.
    github_token: str | None = None

    # ── Embedding budget ────────────────────────────────────────────
    # Hard ceiling on the number of characters we send to the
    # embedding provider PER input string. The default of 2000 is
    # tuned for Bedrock-hosted ``cohere.embed-multilingual-v3``,
    # which enforces ``maxLength: 2048`` and refuses to auto-
    # truncate. Long function bodies / TextSummary nodes get clipped
    # by the LiteLLM truncate patch (see ``_cognee_patches.py``).
    # Bump this if you switch to OpenAI ``text-embedding-3`` (which
    # accepts up to ~32 KB per input) — embeddings will be more
    # faithful for long symbols.
    embed_max_chars: int = 2000

    # ── Graph write batching ───────────────────────────────────────
    # Maximum number of nodes / custom edges sent to cognee's
    # ``add_data_points`` in a single call. The underlying Ladybug
    # (Kuzu-fork) storage engine has a class of internal assertions
    # (``csr_node_group.cpp:UNREACHABLE_CODE``) that fire when a
    # single transaction asks it to rebuild a very large CSR
    # adjacency list at once. Chunking keeps every transaction
    # comfortably under that threshold and gives operators visible
    # per-batch progress instead of a long opaque "writing…" wait.
    #
    # 500 is the empirically safe ceiling for the Cognee-CodeGraph
    # workload (Canvas-sized real repos: ~2200 nodes + ~2400 edges).
    # Drop it (e.g. 200) if you still see Ladybug assertions on a
    # specific repo; raise it (e.g. 1000) only if you've verified
    # the underlying Kuzu/Ladybug version handles larger batches.
    write_batch_size: int = 500

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        env_prefix="COGNEE_CODEGRAPH_",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("default_languages", mode="before")
    @classmethod
    def _split_languages(cls, value: object) -> object:
        """Accept ``py,js,ts`` (from .env) or a real list (from JSON)."""
        if value is None:
            return ["py", "js", "jsx", "ts", "tsx", "java"]
        if isinstance(value, str):
            parts = [p.strip().lower() for p in value.split(",")]
            return [p for p in parts if p]
        return value


settings = Settings()
