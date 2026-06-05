"""Runtime configuration for Cognee-Migration.

Settings are loaded from environment + a sibling ``.env`` (in the
service folder, NOT the cognee venv root). Defaults are tuned for
local dev — port 8092 sits next to the other two cognee-stack
services (8090 = Cognee-Service, 8091 = upstream Cognee).
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated env-driven configuration."""

    # ── Service binding ────────────────────────────────────────────
    service_host: str = "0.0.0.0"
    service_port: int = 8092
    log_level: str = "INFO"

    # ── Service account ────────────────────────────────────────────
    # Datasets created by this service are owned by this user.
    # MUST match Cognee-Service's ``COGNEE_UPSTREAM_AUTH_EMAIL`` /
    # ``..._PASSWORD`` so migrations done here are immediately
    # visible to Cognee-Service's /datasets and /search routes
    # without a cross-account permission detour.
    service_email: str = "cognee_service@cognee.example.com"
    service_password: str = "change-me-in-prod"

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        env_prefix="COGNEE_MIGRATION_",
        extra="ignore",
        case_sensitive=False,
    )


settings = Settings()
