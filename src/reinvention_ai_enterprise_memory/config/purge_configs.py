"""Purge configuration and time helpers."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger(__name__)


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def resolve_purge_timezone(timezone_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        logger.warning(
            "Invalid timezone '%s' for purge config. Falling back to UTC.",
            timezone_name,
        )
        return ZoneInfo("UTC")


def compute_project_cutoff_utc_naive(now_local: datetime, ttl_days: float) -> datetime:
    """Compute UTC-naive cutoff timestamp for purge eligibility checks."""
    cutoff_utc = now_local.astimezone(timezone.utc) - timedelta(days=ttl_days)
    return cutoff_utc.replace(tzinfo=None)


def _parse_float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return float(value)
    except ValueError:
        logger.warning(
            "Invalid numeric value for %s=%r. Falling back to %s",
            name,
            value,
            default,
        )
        return default


def _ttl_days_from_env(days_env: str, minutes_env: str, default_days: float) -> float:
    minutes_value = os.getenv(minutes_env)
    if minutes_value is not None and minutes_value.strip() != "":
        ttl_minutes = _parse_float_env(minutes_env, default_days * 24 * 60)
        return max(0.0, ttl_minutes) / (24 * 60)

    ttl_days = _parse_float_env(days_env, default_days)
    return max(0.0, ttl_days)


@dataclass(frozen=True)
class PurgeSettings:
    enabled: bool
    dry_run: bool
    timezone_name: str
    project_init_ttl_days: float
    rag_latest_ttl_days: float
    rag_non_latest_ttl_days: float
    batch_size: int
    runtime_schema_sync: bool = True

    @classmethod
    def from_env(cls) -> "PurgeSettings":
        return cls(
            enabled=env_bool("PURGE_JOB_ENABLED", False),
            dry_run=env_bool("PURGE_DRY_RUN", True),
            # IST by default for current testing; can be moved to GMT/UTC via env.
            timezone_name=os.getenv("PURGE_TIMEZONE", "Asia/Kolkata"),
            project_init_ttl_days=_ttl_days_from_env(
                days_env="PROJECT_INIT_TTL_DAYS_DEFAULT",
                minutes_env="PROJECT_INIT_TTL_MINUTES_DEFAULT",
                default_days=90,
            ),
            rag_latest_ttl_days=_ttl_days_from_env(
                days_env="RAG_LATEST_TTL_DAYS_DEFAULT",
                minutes_env="RAG_LATEST_TTL_MINUTES_DEFAULT",
                default_days=180,
            ),
            rag_non_latest_ttl_days=_ttl_days_from_env(
                days_env="RAG_NON_LATEST_TTL_DAYS_DEFAULT",
                minutes_env="RAG_NON_LATEST_TTL_MINUTES_DEFAULT",
                default_days=90,
            ),
            batch_size=max(1, int(os.getenv("PURGE_BATCH_SIZE", "100"))),
            # Keep enabled by default for backward compatibility.
            # Set to false in production once migrations are applied.
            runtime_schema_sync=env_bool("PURGE_RUNTIME_SCHEMA_SYNC", True),
        )
