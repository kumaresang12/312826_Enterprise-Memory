"""Postgres-backed registry of collection metadata.

Cognee upstream creates a dataset lazily on first ``/add`` call. We
need the rich "collection" metadata (description, visibility, doc type,
metadata-config) BEFORE any files exist, so we persist it in our own
Postgres table and join with the upstream dataset list on read.

Why Postgres (and not the previous JSON file):
    * upstream Cognee already runs on Postgres in this stack \u2014 same DB
      family, same ops playbook, same backup story.
    * safe for multi-worker (asyncpg pool + UNIQUE constraint on name).
    * JSONB columns let us keep ``document_types`` and ``metadata_fields``
      schemaless without an extra migration per change.

Schema is created/repaired on startup via :func:`init_store`.
"""
from __future__ import annotations

import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Any

import asyncpg

from .config import settings

# Public-facing collection identifier: ``EM-DS-`` + 6 random digits.
# ~1M space; on collision we retry up to ``_ID_MAX_RETRIES`` times.
_ID_PREFIX = "EM-DS-"
_ID_MAX_RETRIES = 20
_UPLOAD_ID_PREFIX = "EM-UP-"

_DEFAULT_LLM_OCR = False
_DEFAULT_OLD_FILE_THRESHOLD_DAYS = 730
_DEFAULT_DATA_RETENTION_POLICY = "expiry_365_auto_archive_90d"
_DEFAULT_RETENTION_DEFAULT_EXPIRY_DAYS = 365
_DEFAULT_RETENTION_AUTO_ARCHIVE_AFTER_DAYS = 7
_DEFAULT_RETENTION_EXPIRY_WARNING_DAYS = 7
_DEFAULT_RETENTION_COLD_THRESHOLD_DAYS = 90
_DEFAULT_RETENTION_UNARCHIVE_EXTEND_DAYS = 14
_DEFAULT_RETENTION_ENABLE_AUTO_ARCHIVING = True


def _new_external_id() -> str:
    return f"{_ID_PREFIX}{secrets.randbelow(1_000_000):06d}"


def _new_upload_id() -> str:
    return f"{_UPLOAD_ID_PREFIX}{secrets.randbelow(1_000_000):06d}"

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
_TABLE: str = '"em".em_collections'  # set in init_store()
_UPLOADS_TABLE: str = '"em".em_collection_uploads'  # set in init_store()
_JOBS_TABLE: str = '"em".em_repo_jobs'  # set in init_store()

def _validate_ident(name: str) -> str:
    if not name or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"invalid Postgres identifier: {name!r}")
    return name

_SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS {schema};
CREATE TABLE IF NOT EXISTS {schema}.em_collections (
    name             TEXT PRIMARY KEY,
    description      TEXT NOT NULL DEFAULT '',
    visibility       TEXT NOT NULL DEFAULT 'private',
    document_types   JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata_fields  JSONB NOT NULL DEFAULT '[]'::jsonb,
    llm_ocr                   BOOLEAN NOT NULL DEFAULT FALSE,
    old_file_threshold_days   INTEGER NOT NULL DEFAULT 730,
    data_retention_policy     TEXT NOT NULL DEFAULT 'expiry_365_auto_archive_90d',
    retention_default_expiry_days         INTEGER NOT NULL DEFAULT 365,
    retention_auto_archive_after_days     INTEGER NOT NULL DEFAULT 7,
    retention_expiry_warning_days         INTEGER NOT NULL DEFAULT 7,
    retention_cold_document_threshold_days INTEGER NOT NULL DEFAULT 90,
    retention_unarchive_extend_days       INTEGER NOT NULL DEFAULT 14,
    retention_enable_auto_archiving       BOOLEAN NOT NULL DEFAULT TRUE,
    parent_collection_id      TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_status      TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_started_at  TIMESTAMPTZ;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_finished_at TIMESTAMPTZ;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_error       TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS external_id         TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS llm_ocr                   BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS old_file_threshold_days   INTEGER NOT NULL DEFAULT 730;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS data_retention_policy     TEXT NOT NULL DEFAULT 'expiry_365_auto_archive_90d';
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_default_expiry_days         INTEGER NOT NULL DEFAULT 365;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_auto_archive_after_days     INTEGER NOT NULL DEFAULT 7;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_expiry_warning_days         INTEGER NOT NULL DEFAULT 7;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_cold_document_threshold_days INTEGER NOT NULL DEFAULT 90;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_unarchive_extend_days       INTEGER NOT NULL DEFAULT 14;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS retention_enable_auto_archiving       BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS parent_collection_id      TEXT;
-- Last-used code-repository ingest inputs, so the UI can pre-fill them when
-- the collection is reopened. The GitHub PAT is intentionally NOT persisted
-- (memory-only — see repo/codify routers).
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS repo_github_url  TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS repo_branch      TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS repo_languages   TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS repo_build_graph BOOLEAN NOT NULL DEFAULT FALSE;
-- Drop legacy collection-level chunking / embedding / retrieval / permission
-- columns. These were removed from the API; existing deployments shed the
-- now-unused columns (and their data) on next startup.
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS chunking_strategy;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS chunk_size_tokens;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS chunk_overlap_tokens;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS embedding_model;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS previous_embedding_model;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS embedding_updated_at;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS embedding_update_mode;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS retrieval_search_strategy;
ALTER TABLE {schema}.em_collections DROP COLUMN IF EXISTS permissions;
CREATE UNIQUE INDEX IF NOT EXISTS em_collections_external_id_uq
    ON {schema}.em_collections (external_id);
"""

_UPLOADS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS {schema}.em_collection_uploads (
    id                           TEXT PRIMARY KEY,
    collection_name              TEXT NOT NULL,
    files                        JSONB NOT NULL DEFAULT '[]'::jsonb,
    document_description         TEXT NOT NULL DEFAULT '',
    metadata_tags                JSONB NOT NULL DEFAULT '[]'::jsonb,
    language                     TEXT,
    content_type                 TEXT,
    source_system                TEXT,
    document_permission          TEXT NOT NULL DEFAULT 'private',
    domain                       TEXT,
    client                       TEXT,
    regulation                   TEXT,
    product_version              TEXT,
    confidentiality              TEXT,
    llm_ocr_override             BOOLEAN,
    skip_image_url_vectorisation BOOLEAN NOT NULL DEFAULT FALSE,
    apply_pii_scrubbing          BOOLEAN NOT NULL DEFAULT FALSE,
    share_to                     JSONB NOT NULL DEFAULT '[]'::jsonb,
    upload_source                TEXT,
    source_preset                TEXT,
    amends_existing              BOOLEAN NOT NULL DEFAULT FALSE,
    upload_status                TEXT NOT NULL DEFAULT 'pending',
    upstream_result              JSONB,
    created_at                   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Removed per-document override that inherited from the (now-removed)
-- collection-level chunking_strategy.
ALTER TABLE {schema}.em_collection_uploads DROP COLUMN IF EXISTS chunking_strategy_override;
-- Repo/codify ingest jobs. ``job_type`` distinguishes the text path
-- (``repo`` -> upstream /add + /cognify) from the structural path
-- (``codify`` -> upstream /code/datapoints). ``counts`` is a free-form
-- JSONB progress blob written by the routers.
CREATE TABLE IF NOT EXISTS {schema}.em_repo_jobs (
    job_id          TEXT PRIMARY KEY,
    collection_name TEXT NOT NULL,
    job_type        TEXT NOT NULL DEFAULT 'repo',
    source          TEXT,
    status          TEXT NOT NULL DEFAULT 'queued',
    message         TEXT NOT NULL DEFAULT '',
    error           TEXT,
    counts          JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS em_repo_jobs_collection_idx
    ON {schema}.em_repo_jobs (collection_name);

-- Online migrations for em_repo_jobs tables created before these columns
-- existed (CREATE TABLE IF NOT EXISTS won't add columns to an old table).
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS job_type   TEXT NOT NULL DEFAULT 'repo';
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS source     TEXT;
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS error      TEXT;
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS counts     JSONB NOT NULL DEFAULT '{{}}'::jsonb;
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE {schema}.em_repo_jobs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
"""

_SELECT_COLS = (
    "external_id AS id, name, description, visibility, document_types, metadata_fields,"
    " llm_ocr,"
    " old_file_threshold_days, data_retention_policy,"
    " retention_default_expiry_days, retention_auto_archive_after_days,"
    " retention_expiry_warning_days, retention_cold_document_threshold_days,"
    " retention_unarchive_extend_days, retention_enable_auto_archiving,"
    " parent_collection_id,"
    " repo_github_url, repo_branch, repo_languages, repo_build_graph,"
    " created_at, updated_at,"
    " cognify_status, cognify_started_at, cognify_finished_at, cognify_error"
)


def _utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    for k in (
        "document_types",
        "metadata_fields",
    ):
        v = d.get(k)
        if isinstance(v, str):
            try:
                d[k] = json.loads(v)
            except ValueError:
                d[k] = []
        elif v is None:
            d[k] = []
    d["llm_ocr"] = bool(d.get("llm_ocr", _DEFAULT_LLM_OCR))
    d["old_file_threshold_days"] = (
        _DEFAULT_OLD_FILE_THRESHOLD_DAYS
        if d.get("old_file_threshold_days") is None
        else int(d["old_file_threshold_days"])
    )
    d["data_retention_policy"] = (
        d.get("data_retention_policy") or _DEFAULT_DATA_RETENTION_POLICY
    )
    d["retention_default_expiry_days"] = (
        _DEFAULT_RETENTION_DEFAULT_EXPIRY_DAYS
        if d.get("retention_default_expiry_days") is None
        else int(d["retention_default_expiry_days"])
    )
    d["retention_auto_archive_after_days"] = (
        _DEFAULT_RETENTION_AUTO_ARCHIVE_AFTER_DAYS
        if d.get("retention_auto_archive_after_days") is None
        else int(d["retention_auto_archive_after_days"])
    )
    d["retention_expiry_warning_days"] = (
        _DEFAULT_RETENTION_EXPIRY_WARNING_DAYS
        if d.get("retention_expiry_warning_days") is None
        else int(d["retention_expiry_warning_days"])
    )
    d["retention_cold_document_threshold_days"] = (
        _DEFAULT_RETENTION_COLD_THRESHOLD_DAYS
        if d.get("retention_cold_document_threshold_days") is None
        else int(d["retention_cold_document_threshold_days"])
    )
    d["retention_unarchive_extend_days"] = (
        _DEFAULT_RETENTION_UNARCHIVE_EXTEND_DAYS
        if d.get("retention_unarchive_extend_days") is None
        else int(d["retention_unarchive_extend_days"])
    )
    d["retention_enable_auto_archiving"] = bool(
        d.get("retention_enable_auto_archiving", _DEFAULT_RETENTION_ENABLE_AUTO_ARCHIVING)
    )
    d["parent_collection_id"] = d.get("parent_collection_id")
    d["repo_github_url"] = d.get("repo_github_url") or ""
    d["repo_branch"] = d.get("repo_branch") or ""
    d["repo_languages"] = d.get("repo_languages") or ""
    d["repo_build_graph"] = bool(d.get("repo_build_graph", False))
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    d["cognify_started_at"]  = _utc_iso(d.get("cognify_started_at"))
    d["cognify_finished_at"] = _utc_iso(d.get("cognify_finished_at"))
    return d


def _safe_dsn(dsn: str) -> str:
    try:
        scheme, rest = dsn.split("://", 1)
        if "@" in rest and ":" in rest.split("@", 1)[0]:
            creds, tail = rest.split("@", 1)
            user, _ = creds.split(":", 1)
            return f"{scheme}://{user}:***@{tail}"
    except ValueError:
        pass
    return dsn


async def init_store() -> None:
    """Create the asyncpg pool and ensure the schema. Idempotent."""
    global _pool, _TABLE, _UPLOADS_TABLE, _JOBS_TABLE
    if _pool is not None:
        return
    dsn = settings.local_db_dsn
    schema = _validate_ident(settings.local_db_schema)
    _TABLE = f'"{schema}".em_collections'
    _UPLOADS_TABLE = f'"{schema}".em_collection_uploads'
    _JOBS_TABLE = f'"{schema}".em_repo_jobs'
    logger.info(
        "connecting local metadata store \u2014 %s schema=%s", _safe_dsn(dsn), schema
    )
    _pool = await asyncpg.create_pool(
        dsn=dsn,
        min_size=1,
        max_size=settings.local_db_pool_max,
        command_timeout=settings.local_db_command_timeout,
    )
    async with _pool.acquire() as conn:
        await conn.execute(_SCHEMA_SQL.format(schema=f'"{schema}"'))
        await conn.execute(_UPLOADS_SCHEMA_SQL.format(schema=f'"{schema}"'))
        # Backfill external_id for any legacy rows (pre-id schema).
        legacy = await conn.fetch(
            f"SELECT name FROM {_TABLE} WHERE external_id IS NULL"
        )
        for row in legacy:
            for _ in range(_ID_MAX_RETRIES):
                new_id = _new_external_id()
                try:
                    await conn.execute(
                        f"UPDATE {_TABLE} SET external_id = $1 WHERE name = $2",
                        new_id, row["name"],
                    )
                    break
                except asyncpg.UniqueViolationError:
                    continue
        if legacy:
            logger.info("backfilled external_id for %d legacy collection(s)", len(legacy))
    logger.info("local metadata store ready (%s)", _TABLE)


async def shutdown_store() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def _get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("store not initialised \u2014 call init_store() at app startup")
    return _pool


# \u2500\u2500 Public API (unchanged signatures vs. previous JSON store) \u2500\u2500\u2500\u2500\u2500
async def list_all() -> list[dict[str, Any]]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_SELECT_COLS} FROM {_TABLE} ORDER BY created_at"
        )
    return [_row_to_dict(r) for r in rows]


async def get(name: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_SELECT_COLS} FROM {_TABLE} WHERE name = $1",
            name,
        )
    return _row_to_dict(row) if row else None


async def get_by_id(external_id: str) -> dict[str, Any] | None:
    """Look up by the public ``EM-DS-NNNNNN`` identifier."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_SELECT_COLS} FROM {_TABLE} WHERE external_id = $1",
            external_id,
        )
    return _row_to_dict(row) if row else None


async def create(record: dict[str, Any]) -> dict[str, Any]:
    pool = _get_pool()
    name = record["name"]
    async with pool.acquire() as conn:
        row = None
        for attempt in range(_ID_MAX_RETRIES):
            new_id = _new_external_id()
            try:
                row = await conn.fetchrow(
                    f"""
                    INSERT INTO {_TABLE}
                        (name, external_id, description, visibility,
                         document_types, metadata_fields, llm_ocr,
                        old_file_threshold_days, data_retention_policy,
                        retention_default_expiry_days, retention_auto_archive_after_days,
                        retention_expiry_warning_days, retention_cold_document_threshold_days,
                        retention_unarchive_extend_days, retention_enable_auto_archiving,
                        parent_collection_id,
                        repo_github_url, repo_branch, repo_languages, repo_build_graph)
                    VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20)
                    RETURNING {_SELECT_COLS}
                    """,
                    name,
                    new_id,
                    record.get("description", "") or "",
                    record.get("visibility", "private"),
                    json.dumps(record.get("document_types") or []),
                    json.dumps(record.get("metadata_fields") or []),
                    bool(record.get("llm_ocr", _DEFAULT_LLM_OCR)),
                    int(record.get("old_file_threshold_days", _DEFAULT_OLD_FILE_THRESHOLD_DAYS)),
                    record.get("data_retention_policy") or _DEFAULT_DATA_RETENTION_POLICY,
                    int(record.get("retention_default_expiry_days", _DEFAULT_RETENTION_DEFAULT_EXPIRY_DAYS)),
                    int(record.get("retention_auto_archive_after_days", _DEFAULT_RETENTION_AUTO_ARCHIVE_AFTER_DAYS)),
                    int(record.get("retention_expiry_warning_days", _DEFAULT_RETENTION_EXPIRY_WARNING_DAYS)),
                    int(record.get("retention_cold_document_threshold_days", _DEFAULT_RETENTION_COLD_THRESHOLD_DAYS)),
                    int(record.get("retention_unarchive_extend_days", _DEFAULT_RETENTION_UNARCHIVE_EXTEND_DAYS)),
                    bool(record.get("retention_enable_auto_archiving", _DEFAULT_RETENTION_ENABLE_AUTO_ARCHIVING)),
                    record.get("parent_collection_id"),
                    record.get("repo_github_url") or None,
                    record.get("repo_branch") or None,
                    record.get("repo_languages") or None,
                    bool(record.get("repo_build_graph", False)),
                )
                break
            except asyncpg.UniqueViolationError as exc:
                # Distinguish the two unique constraints (name vs external_id).
                msg = str(exc).lower()
                if "em_collections_external_id_uq" in msg or "external_id" in msg:
                    if attempt == _ID_MAX_RETRIES - 1:
                        raise RuntimeError(
                            "could not allocate a unique EM-DS-XXXXXX id after retries"
                        ) from exc
                    continue
                raise ValueError(f"collection {name!r} already exists") from exc
    return _row_to_dict(row)


async def update(name: str, patch: dict[str, Any]) -> dict[str, Any]:
    pool = _get_pool()
    fields: list[str] = []
    values: list[Any] = []
    for k in ("description", "visibility"):
        if k in patch:
            fields.append(f"{k} = ${len(values) + 1}")
            values.append(patch[k])
    for k in ("document_types", "metadata_fields"):
        if k in patch:
            fields.append(f"{k} = ${len(values) + 1}::jsonb")
            values.append(json.dumps(patch[k] or []))
    for k in (
        "llm_ocr",
        "old_file_threshold_days",
        "data_retention_policy",
        "retention_default_expiry_days",
        "retention_auto_archive_after_days",
        "retention_expiry_warning_days",
        "retention_cold_document_threshold_days",
        "retention_unarchive_extend_days",
        "retention_enable_auto_archiving",
        "parent_collection_id",
        "repo_github_url",
        "repo_branch",
        "repo_languages",
        "repo_build_graph",
    ):
        if k in patch:
            fields.append(f"{k} = ${len(values) + 1}")
            values.append(patch[k])
    if not fields:
        existing = await get(name)
        if existing is None:
            raise KeyError(name)
        return existing
    fields.append("updated_at = now()")
    values.append(name)
    sql = (
        f"UPDATE {_TABLE} SET {', '.join(fields)} WHERE name = ${len(values)} "
        f"RETURNING {_SELECT_COLS}"
    )
    async with pool.acquire() as conn:
        row = await conn.fetchrow(sql, *values)
    if row is None:
        raise KeyError(name)
    return _row_to_dict(row)


async def delete(name: str) -> bool:
    pool = _get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute(f"DELETE FROM {_TABLE} WHERE name = $1", name)
    try:
        return int(res.split()[-1]) > 0
    except (ValueError, IndexError):
        return False


async def set_cognify_status(
    name: str,
    status: str,
    *,
    error: str | None = None,
    started: bool = False,
    finished: bool = False,
) -> None:
    """Update the cognify state machine for a collection.

    status: 'running' | 'succeeded' | 'failed'
    started=True  → set cognify_started_at = now()
    finished=True → set cognify_finished_at = now()
    """
    pool = _get_pool()
    sets = ["cognify_status = $1", "cognify_error = $2"]
    if started:
        sets.append("cognify_started_at = now()")
        sets.append("cognify_finished_at = NULL")
    if finished:
        sets.append("cognify_finished_at = now()")
    sql = f"UPDATE {_TABLE} SET {', '.join(sets)} WHERE name = $3"
    async with pool.acquire() as conn:
        await conn.execute(sql, status, error, name)


# ── Upload records ─────────────────────────────────────────────────────

_UPLOAD_SELECT_COLS = (
    "id, collection_name, files, document_description, metadata_tags,"
    " language, content_type, source_system, document_permission,"
    " domain, client, regulation, product_version, confidentiality,"
    " llm_ocr_override,"
    " skip_image_url_vectorisation, apply_pii_scrubbing,"
    " share_to, upload_source, source_preset, amends_existing,"
    " upload_status, upstream_result, created_at, updated_at"
)


def _upload_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    for k in ("files", "metadata_tags", "share_to"):
        v = d.get(k)
        if isinstance(v, str):
            try:
                d[k] = json.loads(v)
            except ValueError:
                d[k] = []
        elif v is None:
            d[k] = []
    if isinstance(d.get("upstream_result"), str):
        try:
            d["upstream_result"] = json.loads(d["upstream_result"])
        except ValueError:
            pass
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    return d

_JOB_SELECT_COLS = (
    "job_id, collection_name, job_type, source, status, message, error,"
    " counts, created_at, updated_at"
)


def _job_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    counts = d.get("counts")
    if isinstance(counts, str):
        try:
            d["counts"] = json.loads(counts)
        except ValueError:
            d["counts"] = {}
    elif counts is None:
        d["counts"] = {}
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    return d

async def create_upload_record(collection_name: str, data: dict[str, Any]) -> dict[str, Any]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        for _ in range(_ID_MAX_RETRIES):
            new_id = _new_upload_id()
            try:
                row = await conn.fetchrow(
                    f"""
                    INSERT INTO {_UPLOADS_TABLE} (
                        id, collection_name, files,
                        document_description, metadata_tags,
                        language, content_type, source_system, document_permission,
                        domain, client, regulation, product_version, confidentiality,
                        llm_ocr_override,
                        skip_image_url_vectorisation, apply_pii_scrubbing,
                        share_to, upload_source, source_preset, amends_existing,
                        upload_status
                    ) VALUES (
                        $1, $2, $3::jsonb,
                        $4, $5::jsonb,
                        $6, $7, $8, $9,
                        $10, $11, $12, $13, $14,
                        $15,
                        $16, $17,
                        $18::jsonb, $19, $20, $21,
                        $22
                    )
                    RETURNING {_UPLOAD_SELECT_COLS}
                    """,
                    new_id, collection_name,
                    json.dumps(data.get("files") or []),
                    data.get("document_description") or "",
                    json.dumps(data.get("metadata_tags") or []),
                    data.get("language"),
                    data.get("content_type"),
                    data.get("source_system"),
                    data.get("document_permission") or "private",
                    data.get("domain"),
                    data.get("client"),
                    data.get("regulation"),
                    data.get("product_version"),
                    data.get("confidentiality"),
                    data.get("llm_ocr_override"),
                    bool(data.get("skip_image_url_vectorisation", False)),
                    bool(data.get("apply_pii_scrubbing", False)),
                    json.dumps(data.get("share_to") or []),
                    data.get("upload_source"),
                    data.get("source_preset"),
                    bool(data.get("amends_existing", False)),
                    "pending",
                )
                return _upload_row_to_dict(row)
            except asyncpg.UniqueViolationError:
                continue
    raise RuntimeError("could not allocate a unique EM-UP-XXXXXX id after retries")


async def update_upload_status(
    upload_id: str,
    status: str,
    upstream_result: Any = None,
) -> None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            f"""
            UPDATE {_UPLOADS_TABLE}
            SET upload_status = $1, upstream_result = $2::jsonb, updated_at = now()
            WHERE id = $3
            """,
            status,
            json.dumps(upstream_result) if upstream_result is not None else None,
            upload_id,
        )


async def update_upload_metadata(upload_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    """Patch mutable metadata columns of an upload record."""
    pool = _get_pool()
    _EDITABLE = (
        "document_description", "metadata_tags", "language", "content_type",
        "source_system", "document_permission", "domain", "client", "regulation",
        "product_version", "confidentiality",
        "llm_ocr_override", "skip_image_url_vectorisation", "apply_pii_scrubbing",
        "upload_source", "source_preset", "amends_existing",
    )
    _JSONB = {"metadata_tags", "share_to"}
    fields: list[str] = []
    values: list[Any] = []
    for k in _EDITABLE:
        if k not in patch:
            continue
        if k in _JSONB:
            fields.append(f"{k} = ${len(values) + 1}::jsonb")
            values.append(json.dumps(patch[k] if patch[k] is not None else []))
        else:
            fields.append(f"{k} = ${len(values) + 1}")
            values.append(patch[k])
    if "share_to" in patch:
        fields.append(f"share_to = ${len(values) + 1}::jsonb")
        values.append(json.dumps(patch["share_to"] if patch["share_to"] is not None else []))
    if not fields:
        return await get_upload_record(upload_id)
    fields.append("updated_at = now()")
    values.append(upload_id)
    sql = (
        f"UPDATE {_UPLOADS_TABLE} SET {', '.join(fields)} WHERE id = ${len(values)}"
        f" RETURNING {_UPLOAD_SELECT_COLS}"
    )
    async with pool.acquire() as conn:
        row = await conn.fetchrow(sql, *values)
    return _upload_row_to_dict(row) if row else None


async def get_upload_record(upload_id: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_UPLOAD_SELECT_COLS} FROM {_UPLOADS_TABLE} WHERE id = $1",
            upload_id,
        )
    return _upload_row_to_dict(row) if row else None


async def list_uploads_for_collection(collection_name: str) -> list[dict[str, Any]]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_UPLOAD_SELECT_COLS} FROM {_UPLOADS_TABLE}"
            f" WHERE collection_name = $1 ORDER BY created_at DESC",
            collection_name,
        )
    return [_upload_row_to_dict(r) for r in rows]


async def create_repo_job(
    job_id: str,
    collection_name: str,
    *,
    source: str | None = None,
    status: str = "queued",
    message: str = "",
    job_type: str = "repo",
) -> None:
    """Insert a new ingest job row (text ``repo`` or structural ``codify``)."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO {_JOBS_TABLE}
                (job_id, collection_name, job_type, source, status, message)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (job_id) DO UPDATE SET
                collection_name = EXCLUDED.collection_name,
                job_type        = EXCLUDED.job_type,
                source          = EXCLUDED.source,
                status          = EXCLUDED.status,
                message         = EXCLUDED.message,
                updated_at      = now()
            """,
            job_id, collection_name, job_type, source, status, message[:2000],
        )


async def update_repo_job(
    job_id: str,
    *,
    status: str | None = None,
    message: str | None = None,
    counts: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    """Patch the mutable fields of an ingest job. Unset args are skipped."""
    pool = _get_pool()
    sets: list[str] = []
    values: list[Any] = []
    if status is not None:
        sets.append(f"status = ${len(values) + 1}")
        values.append(status)
    if message is not None:
        sets.append(f"message = ${len(values) + 1}")
        values.append(message[:2000])
    if counts is not None:
        sets.append(f"counts = ${len(values) + 1}::jsonb")
        values.append(json.dumps(counts))
    if error is not None:
        sets.append(f"error = ${len(values) + 1}")
        values.append(error[:2000])
    sets.append("updated_at = now()")
    values.append(job_id)
    sql = f"UPDATE {_JOBS_TABLE} SET {', '.join(sets)} WHERE job_id = ${len(values)}"
    async with pool.acquire() as conn:
        await conn.execute(sql, *values)


async def get_repo_job(job_id: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_JOB_SELECT_COLS} FROM {_JOBS_TABLE} WHERE job_id = $1",
            job_id,
        )
    return _job_row_to_dict(row) if row else None


async def list_repo_jobs(collection_name: str) -> list[dict[str, Any]]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_JOB_SELECT_COLS} FROM {_JOBS_TABLE} "
            f"WHERE collection_name = $1 ORDER BY created_at DESC",
            collection_name,
        )
    return [_job_row_to_dict(r) for r in rows]
