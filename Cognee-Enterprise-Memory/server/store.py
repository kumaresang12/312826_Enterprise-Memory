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
from .crypto import encrypt_secret

# Public-facing collection identifier: ``EM-DS-`` + 6 random digits.
# ~1M space; on collision we retry up to ``_ID_MAX_RETRIES`` times.
_ID_PREFIX = "EM-DS-"
_ID_MAX_RETRIES = 20
_UPLOAD_ID_PREFIX = "EM-UP-"
# Knowledge-source identifiers (split out of the legacy uploads table).
_KNOWLEDGE_ID_PREFIX = "EM-KN-"
_KNOWLEDGE_FILE_ID_PREFIX = "EM-KF-"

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


def _new_knowledge_id() -> str:
    return f"{_KNOWLEDGE_ID_PREFIX}{secrets.randbelow(1_000_000):06d}"


def _new_knowledge_file_id() -> str:
    return f"{_KNOWLEDGE_FILE_ID_PREFIX}{secrets.randbelow(1_000_000):06d}"

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
_TABLE: str = '"em".em_collections'  # set in init_store()
_UPLOADS_TABLE: str = '"em".em_collection_uploads'  # set in init_store()
_JOBS_TABLE: str = '"em".em_repo_jobs'  # set in init_store()
_KNOWLEDGE_TABLE: str = '"em".em_knowledge'  # set in init_store()
_KNOWLEDGE_META_TABLE: str = '"em".em_knowledge_metadata'  # set in init_store()
_KNOWLEDGE_FILES_TABLE: str = '"em".em_knowledge_files'  # set in init_store()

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
-- DEPRECATED: code-repository ingest inputs. These moved to em_knowledge as a
-- ``git_repo`` source (see _KNOWLEDGE_SCHEMA_SQL). The columns are kept here for
-- one release so _migrate_collection_repos_to_knowledge can read+relocate them;
-- the API no longer reads or writes them. Drop in a later release.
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

# ── Knowledge-source schema (supersedes em_collection_uploads) ──────────
# em_knowledge      : one row per knowledge SOURCE (file upload, directory
#                     link, API connector, or MCP connector). Kind-specific
#                     columns are nullable and only filled for that kind.
# em_knowledge_files: one row PER FILE under a knowledge source, each with its
#                     own ingestion status (a source may carry many files).
# em_knowledge_metadata: 1:1 with em_knowledge — the Metadata / Access control /
#                     Source tagging / Versioning fields shared by all files.
_KNOWLEDGE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS {schema}.em_knowledge (
    id                    TEXT PRIMARY KEY,
    collection_name       TEXT NOT NULL,
    source_type           TEXT NOT NULL,
    description           TEXT NOT NULL DEFAULT '',
    -- Link to directories
    directory_provider    TEXT,
    directory_url         TEXT,
    -- API connector
    connector             TEXT,
    base_url              TEXT,
    auth_type             TEXT,
    sync_mode             TEXT,
    -- MCP connector
    mcp_server_name       TEXT,
    endpoint_url          TEXT,
    capabilities          JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- Code repository (git_repo) — relocated from em_collections. The GitHub
    -- PAT is intentionally NOT persisted (memory-only — see repo/codify routers).
    repo_github_url       TEXT,
    repo_branch           TEXT,
    repo_languages        TEXT,
    repo_build_graph      BOOLEAN NOT NULL DEFAULT FALSE,
    -- Shared secret (Fernet ciphertext; NEVER returned raw by the API)
    auth_token_encrypted  TEXT,
    -- Lifecycle (entry-level rollup of per-file ingestion status)
    status                TEXT NOT NULL DEFAULT 'pending',
    version               INTEGER NOT NULL DEFAULT 1,
    is_latest             BOOLEAN NOT NULL DEFAULT TRUE,
    upstream_result       JSONB,
    -- Async ingest-job tracking for git_repo sources (supersedes em_repo_jobs).
    -- Holds the LATEST repo/codify job's state; live progress is in-memory.
    job_id                TEXT,
    job_type              TEXT,
    job_status            TEXT,
    job_message           TEXT,
    job_error             TEXT,
    job_counts            JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    job_started_at        TIMESTAMPTZ,
    job_finished_at       TIMESTAMPTZ,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS em_knowledge_collection_idx
    ON {schema}.em_knowledge (collection_name);
-- Online migrations for em_knowledge tables created before the job columns.
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_id          TEXT;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_type        TEXT;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_status      TEXT;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_message     TEXT;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_error       TEXT;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_counts      JSONB NOT NULL DEFAULT '{{}}'::jsonb;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_started_at  TIMESTAMPTZ;
ALTER TABLE {schema}.em_knowledge ADD COLUMN IF NOT EXISTS job_finished_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS em_knowledge_job_idx ON {schema}.em_knowledge (job_id);

CREATE TABLE IF NOT EXISTS {schema}.em_knowledge_files (
    id                TEXT PRIMARY KEY,
    knowledge_id      TEXT NOT NULL REFERENCES {schema}.em_knowledge(id) ON DELETE CASCADE,
    file_name         TEXT NOT NULL,
    content_type      TEXT,
    file_size         INTEGER,
    storage_path      TEXT,
    ingestion_status  TEXT NOT NULL DEFAULT 'pending',
    error_message     TEXT,
    chunks_count      INTEGER,
    upstream_result   JSONB,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS em_knowledge_files_knowledge_idx
    ON {schema}.em_knowledge_files (knowledge_id);

CREATE TABLE IF NOT EXISTS {schema}.em_knowledge_metadata (
    knowledge_id                 TEXT PRIMARY KEY
        REFERENCES {schema}.em_knowledge(id) ON DELETE CASCADE,
    document_description         TEXT NOT NULL DEFAULT '',
    metadata_tags                JSONB NOT NULL DEFAULT '[]'::jsonb,
    language                     TEXT,
    content_type                 TEXT,
    source_system                TEXT,
    domain                       TEXT,
    client                       TEXT,
    regulation                   TEXT,
    product_version              TEXT,
    confidentiality              TEXT,
    document_permission          TEXT NOT NULL DEFAULT 'private',
    share_to                     JSONB NOT NULL DEFAULT '[]'::jsonb,
    upload_source                TEXT,
    source_preset                TEXT,
    amends_existing              BOOLEAN NOT NULL DEFAULT FALSE,
    llm_ocr_override             BOOLEAN,
    skip_image_url_vectorisation BOOLEAN NOT NULL DEFAULT FALSE,
    apply_pii_scrubbing          BOOLEAN NOT NULL DEFAULT FALSE,
    created_at                   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                   TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_SELECT_COLS = (
    "external_id AS id, name, description, visibility, document_types, metadata_fields,"
    " llm_ocr,"
    " old_file_threshold_days, data_retention_policy,"
    " retention_default_expiry_days, retention_auto_archive_after_days,"
    " retention_expiry_warning_days, retention_cold_document_threshold_days,"
    " retention_unarchive_extend_days, retention_enable_auto_archiving,"
    " parent_collection_id,"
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
    global _KNOWLEDGE_TABLE, _KNOWLEDGE_META_TABLE, _KNOWLEDGE_FILES_TABLE
    if _pool is not None:
        return
    dsn = settings.local_db_dsn
    schema = _validate_ident(settings.local_db_schema)
    _TABLE = f'"{schema}".em_collections'
    _UPLOADS_TABLE = f'"{schema}".em_collection_uploads'
    _JOBS_TABLE = f'"{schema}".em_repo_jobs'
    _KNOWLEDGE_TABLE = f'"{schema}".em_knowledge'
    _KNOWLEDGE_META_TABLE = f'"{schema}".em_knowledge_metadata'
    _KNOWLEDGE_FILES_TABLE = f'"{schema}".em_knowledge_files'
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
        await conn.execute(_KNOWLEDGE_SCHEMA_SQL.format(schema=f'"{schema}"'))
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
        await _migrate_uploads_to_knowledge(conn)
        await _migrate_collection_repos_to_knowledge(conn)
        # Legacy tables are fully superseded by em_knowledge* — drop them after the
        # one-time migrations above have run (em_repo_jobs carried only transient
        # ingest-job state, now tracked on the em_knowledge row).
        await conn.execute(f"DROP TABLE IF EXISTS {_UPLOADS_TABLE}")
        await conn.execute(f"DROP TABLE IF EXISTS {_JOBS_TABLE}")
    logger.info("local metadata store ready (%s)", _TABLE)


async def _migrate_uploads_to_knowledge(conn: asyncpg.Connection) -> None:
    """One-time backfill: em_collection_uploads \u2192 em_knowledge (+metadata +files).

    Runs only when em_knowledge is empty, so it's a no-op on every restart once
    migrated. The legacy uploads table is left in place for one release. Each
    upload becomes one em_knowledge row (``source_type='file_upload'``, reusing
    the EM-UP- id as the knowledge id), one 1:1 em_knowledge_metadata row, and
    one em_knowledge_files row per element of the upload's ``files`` JSONB.
    """
    # The legacy table only exists on deployments that ran a prior release.
    if not await conn.fetchval(f"SELECT to_regclass('{_UPLOADS_TABLE}')"):
        return
    already = await conn.fetchval(f"SELECT count(*) FROM {_KNOWLEDGE_TABLE}")
    if already:
        return
    rows = await conn.fetch(f"SELECT {_UPLOAD_SELECT_COLS} FROM {_UPLOADS_TABLE}")
    if not rows:
        return
    migrated_k = 0
    migrated_f = 0
    for raw in rows:
        u = _upload_row_to_dict(raw)
        status = u.get("upload_status") or "pending"
        try:
            async with conn.transaction():
                await conn.execute(
                    f"""
                    INSERT INTO {_KNOWLEDGE_TABLE}
                        (id, collection_name, source_type, status)
                    VALUES ($1, $2, 'file_upload', $3)
                    """,
                    u["id"], u["collection_name"], status,
                )
                await conn.execute(
                    f"""
                    INSERT INTO {_KNOWLEDGE_META_TABLE} (
                        knowledge_id, document_description, metadata_tags,
                        language, content_type, source_system,
                        domain, client, regulation, product_version, confidentiality,
                        document_permission, share_to,
                        upload_source, source_preset, amends_existing,
                        llm_ocr_override, skip_image_url_vectorisation, apply_pii_scrubbing
                    ) VALUES (
                        $1, $2, $3::jsonb, $4, $5, $6, $7, $8, $9, $10, $11,
                        $12, $13::jsonb, $14, $15, $16, $17, $18, $19
                    )
                    """,
                    u["id"],
                    u.get("document_description") or "",
                    json.dumps(u.get("metadata_tags") or []),
                    u.get("language"), u.get("content_type"), u.get("source_system"),
                    u.get("domain"), u.get("client"), u.get("regulation"),
                    u.get("product_version"), u.get("confidentiality"),
                    u.get("document_permission") or "private",
                    json.dumps(u.get("share_to") or []),
                    u.get("upload_source"), u.get("source_preset"),
                    bool(u.get("amends_existing", False)),
                    u.get("llm_ocr_override"),
                    bool(u.get("skip_image_url_vectorisation", False)),
                    bool(u.get("apply_pii_scrubbing", False)),
                )
                file_status = "completed" if status == "completed" else (
                    "failed" if status == "failed" else "pending"
                )
                for f in (u.get("files") or []):
                    if not isinstance(f, dict):
                        continue
                    for _ in range(_ID_MAX_RETRIES):
                        fid = _new_knowledge_file_id()
                        try:
                            await conn.execute(
                                f"""
                                INSERT INTO {_KNOWLEDGE_FILES_TABLE}
                                    (id, knowledge_id, file_name, content_type,
                                     file_size, ingestion_status)
                                VALUES ($1, $2, $3, $4, $5, $6)
                                """,
                                fid, u["id"],
                                f.get("filename") or "upload.bin",
                                f.get("content_type"),
                                f.get("size"),
                                file_status,
                            )
                            migrated_f += 1
                            break
                        except asyncpg.UniqueViolationError:
                            continue
            migrated_k += 1
        except asyncpg.UniqueViolationError:
            # knowledge id already present (re-run race) \u2014 skip this upload.
            continue
    logger.info(
        "migrated %d upload(s) -> em_knowledge (%d file rows)", migrated_k, migrated_f
    )


async def _migrate_collection_repos_to_knowledge(conn: asyncpg.Connection) -> None:
    """One-time backfill: em_collections.repo_* → em_knowledge ``git_repo`` rows.

    The repo ingest inputs used to live on the collection (UI pre-fill). They now
    belong to em_knowledge as a ``git_repo`` source. For every collection that
    still has a non-empty ``repo_github_url`` and no existing ``git_repo`` source,
    we create one knowledge row (+ its empty 1:1 metadata row). Idempotent: a
    second run skips collections that already have a git_repo source.
    """
    rows = await conn.fetch(
        f"""
        SELECT name, repo_github_url, repo_branch, repo_languages, repo_build_graph
        FROM {_TABLE}
        WHERE repo_github_url IS NOT NULL AND repo_github_url <> ''
        """
    )
    if not rows:
        return
    migrated = 0
    for r in rows:
        exists = await conn.fetchval(
            f"SELECT 1 FROM {_KNOWLEDGE_TABLE}"
            f" WHERE collection_name = $1 AND source_type = 'git_repo' LIMIT 1",
            r["name"],
        )
        if exists:
            continue
        try:
            async with conn.transaction():
                kid = None
                for _ in range(_ID_MAX_RETRIES):
                    candidate = _new_knowledge_id()
                    try:
                        await conn.execute(
                            f"""
                            INSERT INTO {_KNOWLEDGE_TABLE}
                                (id, collection_name, source_type,
                                 repo_github_url, repo_branch, repo_languages, repo_build_graph)
                            VALUES ($1, $2, 'git_repo', $3, $4, $5, $6)
                            """,
                            candidate, r["name"],
                            r["repo_github_url"], r["repo_branch"],
                            r["repo_languages"], bool(r["repo_build_graph"]),
                        )
                        kid = candidate
                        break
                    except asyncpg.UniqueViolationError:
                        continue
                if kid is None:
                    continue
                await conn.execute(
                    f"INSERT INTO {_KNOWLEDGE_META_TABLE} (knowledge_id) VALUES ($1)",
                    kid,
                )
            migrated += 1
        except asyncpg.UniqueViolationError:
            continue
    logger.info("migrated %d collection repo input(s) -> em_knowledge git_repo source(s)", migrated)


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
                        parent_collection_id)
                    VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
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

# ── Knowledge sources (files + connectors) ─────────────────────────────
# NOTE: ``auth_token_encrypted`` is deliberately omitted from the SELECT — the
# raw secret is never returned to the API. Callers see ``has_auth_token`` only.
_KNOWLEDGE_SELECT_COLS = (
    "id, collection_name, source_type, description,"
    " directory_provider, directory_url,"
    " connector, base_url, auth_type, sync_mode,"
    " mcp_server_name, endpoint_url, capabilities,"
    " repo_github_url, repo_branch, repo_languages, repo_build_graph,"
    " (auth_token_encrypted IS NOT NULL) AS has_auth_token,"
    " status, version, is_latest, upstream_result, created_at, updated_at"
)

_KNOWLEDGE_META_SELECT_COLS = (
    "knowledge_id, document_description, metadata_tags, language, content_type,"
    " source_system, domain, client, regulation, product_version, confidentiality,"
    " document_permission, share_to, upload_source, source_preset, amends_existing,"
    " llm_ocr_override, skip_image_url_vectorisation, apply_pii_scrubbing,"
    " created_at, updated_at"
)

_KNOWLEDGE_FILE_SELECT_COLS = (
    "id, knowledge_id, file_name, content_type, file_size, storage_path,"
    " ingestion_status, error_message, chunks_count, upstream_result,"
    " created_at, updated_at, completed_at"
)

# git_repo ingest-job view (job state lives on the em_knowledge row; supersedes
# the old em_repo_jobs table). Shaped like the old job dict for the routers.
_KNOWLEDGE_JOB_SELECT_COLS = (
    "id AS knowledge_id, collection_name, repo_github_url AS source,"
    " job_id, job_type, job_status AS status, job_message AS message,"
    " job_error AS error, job_counts AS counts,"
    " job_started_at, job_finished_at, created_at, updated_at"
)

# Terminal per-file statuses for rollup + completed_at stamping.
_FILE_TERMINAL = {"completed", "failed"}
# Map an ingest job status onto the entry-level em_knowledge.status.
_JOB_TO_KNOWLEDGE_STATUS = {
    "queued": "pending", "running": "processing",
    "success": "completed", "succeeded": "completed", "failed": "failed",
}


def _knowledge_job_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    counts = d.get("counts")
    if isinstance(counts, str):
        try:
            d["counts"] = json.loads(counts)
        except ValueError:
            d["counts"] = {}
    elif counts is None:
        d["counts"] = {}
    for k in ("job_started_at", "job_finished_at", "created_at", "updated_at"):
        d[k] = _utc_iso(d.get(k))
    return d


def _knowledge_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    cap = d.get("capabilities")
    if isinstance(cap, str):
        try:
            d["capabilities"] = json.loads(cap)
        except ValueError:
            d["capabilities"] = []
    elif cap is None:
        d["capabilities"] = []
    if isinstance(d.get("upstream_result"), str):
        try:
            d["upstream_result"] = json.loads(d["upstream_result"])
        except ValueError:
            pass
    d["repo_github_url"] = d.get("repo_github_url") or ""
    d["repo_branch"] = d.get("repo_branch") or ""
    d["repo_languages"] = d.get("repo_languages") or ""
    d["repo_build_graph"] = bool(d.get("repo_build_graph", False))
    d["has_auth_token"] = bool(d.get("has_auth_token"))
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    return d


def _knowledge_meta_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    for k in ("metadata_tags", "share_to"):
        v = d.get(k)
        if isinstance(v, str):
            try:
                d[k] = json.loads(v)
            except ValueError:
                d[k] = []
        elif v is None:
            d[k] = []
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    return d


def _knowledge_file_row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    if isinstance(d.get("upstream_result"), str):
        try:
            d["upstream_result"] = json.loads(d["upstream_result"])
        except ValueError:
            pass
    d["created_at"] = _utc_iso(d.get("created_at"))
    d["updated_at"] = _utc_iso(d.get("updated_at"))
    d["completed_at"] = _utc_iso(d.get("completed_at"))
    return d


def _rollup_status(statuses: list[str]) -> str:
    """Derive an entry-level status from its per-file ingestion statuses."""
    if not statuses:
        return "pending"
    if any(s not in _FILE_TERMINAL for s in statuses):
        return "processing"
    if all(s == "completed" for s in statuses):
        return "completed"
    if all(s == "failed" for s in statuses):
        return "failed"
    return "partial"


async def _recompute_knowledge_status(conn: asyncpg.Connection, knowledge_id: str) -> None:
    rows = await conn.fetch(
        f"SELECT ingestion_status FROM {_KNOWLEDGE_FILES_TABLE} WHERE knowledge_id = $1",
        knowledge_id,
    )
    if not rows:
        return
    rollup = _rollup_status([r["ingestion_status"] for r in rows])
    await conn.execute(
        f"UPDATE {_KNOWLEDGE_TABLE} SET status = $1, updated_at = now() WHERE id = $2",
        rollup, knowledge_id,
    )


async def create_knowledge(
    collection_name: str,
    data: dict[str, Any],
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a knowledge source (+ its 1:1 metadata row and per-file rows).

    ``data`` carries the source fields (``source_type``, connector/directory
    columns, ``auth_token`` raw secret, ``capabilities``) plus a nested
    ``metadata`` dict. ``files`` is a list of ``{filename, content_type, size}``.
    The auth token is Fernet-encrypted before storage; a missing
    EM_SECRET_ENCRYPTION_KEY raises (we never store plaintext).
    """
    files = files or []
    meta = data.get("metadata") or {}
    raw_token = data.get("auth_token")
    enc_token = encrypt_secret(raw_token) if raw_token else None
    pool = _get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = None
            for attempt in range(_ID_MAX_RETRIES):
                kid = _new_knowledge_id()
                try:
                    row = await conn.fetchrow(
                        f"""
                        INSERT INTO {_KNOWLEDGE_TABLE} (
                            id, collection_name, source_type, description,
                            directory_provider, directory_url,
                            connector, base_url, auth_type, sync_mode,
                            mcp_server_name, endpoint_url, capabilities,
                            repo_github_url, repo_branch, repo_languages, repo_build_graph,
                            auth_token_encrypted
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12,
                            $13::jsonb, $14, $15, $16, $17, $18
                        )
                        RETURNING {_KNOWLEDGE_SELECT_COLS}
                        """,
                        kid, collection_name,
                        data["source_type"],
                        data.get("description") or "",
                        data.get("directory_provider"), data.get("directory_url"),
                        data.get("connector"), data.get("base_url"),
                        data.get("auth_type"), data.get("sync_mode"),
                        data.get("mcp_server_name"), data.get("endpoint_url"),
                        json.dumps(data.get("capabilities") or []),
                        data.get("repo_github_url"), data.get("repo_branch"),
                        data.get("repo_languages"),
                        bool(data.get("repo_build_graph", False)),
                        enc_token,
                    )
                    break
                except asyncpg.UniqueViolationError:
                    if attempt == _ID_MAX_RETRIES - 1:
                        raise RuntimeError(
                            "could not allocate a unique EM-KN-XXXXXX id after retries"
                        )
                    continue
            kid = row["id"]
            await conn.execute(
                f"""
                INSERT INTO {_KNOWLEDGE_META_TABLE} (
                    knowledge_id, document_description, metadata_tags,
                    language, content_type, source_system,
                    domain, client, regulation, product_version, confidentiality,
                    document_permission, share_to,
                    upload_source, source_preset, amends_existing,
                    llm_ocr_override, skip_image_url_vectorisation, apply_pii_scrubbing
                ) VALUES (
                    $1, $2, $3::jsonb, $4, $5, $6, $7, $8, $9, $10, $11,
                    $12, $13::jsonb, $14, $15, $16, $17, $18, $19
                )
                """,
                kid,
                meta.get("document_description") or "",
                json.dumps(meta.get("metadata_tags") or []),
                meta.get("language"), meta.get("content_type"), meta.get("source_system"),
                meta.get("domain"), meta.get("client"), meta.get("regulation"),
                meta.get("product_version"), meta.get("confidentiality"),
                meta.get("document_permission") or "private",
                json.dumps(meta.get("share_to") or []),
                meta.get("upload_source"), meta.get("source_preset"),
                bool(meta.get("amends_existing", False)),
                meta.get("llm_ocr_override"),
                bool(meta.get("skip_image_url_vectorisation", False)),
                bool(meta.get("apply_pii_scrubbing", False)),
            )
            for f in files:
                for _ in range(_ID_MAX_RETRIES):
                    fid = _new_knowledge_file_id()
                    try:
                        await conn.execute(
                            f"""
                            INSERT INTO {_KNOWLEDGE_FILES_TABLE}
                                (id, knowledge_id, file_name, content_type,
                                 file_size, storage_path)
                            VALUES ($1, $2, $3, $4, $5, $6)
                            """,
                            fid, kid,
                            f.get("filename") or "upload.bin",
                            f.get("content_type"),
                            f.get("size"),
                            f.get("storage_path"),
                        )
                        break
                    except asyncpg.UniqueViolationError:
                        continue
    return _knowledge_row_to_dict(row)


async def get_knowledge(knowledge_id: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_KNOWLEDGE_SELECT_COLS} FROM {_KNOWLEDGE_TABLE} WHERE id = $1",
            knowledge_id,
        )
    return _knowledge_row_to_dict(row) if row else None


async def list_knowledge_for_collection(collection_name: str) -> list[dict[str, Any]]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_KNOWLEDGE_SELECT_COLS} FROM {_KNOWLEDGE_TABLE}"
            f" WHERE collection_name = $1 ORDER BY created_at DESC",
            collection_name,
        )
    return [_knowledge_row_to_dict(r) for r in rows]


async def update_knowledge_status(
    knowledge_id: str,
    status: str,
    upstream_result: Any = None,
) -> None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            f"""
            UPDATE {_KNOWLEDGE_TABLE}
            SET status = $1, upstream_result = $2::jsonb, updated_at = now()
            WHERE id = $3
            """,
            status,
            json.dumps(upstream_result) if upstream_result is not None else None,
            knowledge_id,
        )


# ── git_repo ingest-job tracking (on the em_knowledge row) ─────────────
async def set_knowledge_job(
    knowledge_id: str,
    *,
    job_id: str | None = None,
    job_type: str | None = None,
    status: str | None = None,
    message: str | None = None,
    counts: dict[str, Any] | None = None,
    error: str | None = None,
    started: bool = False,
    finished: bool = False,
) -> None:
    """Update the latest repo/codify job's state on the git_repo knowledge row.

    Mirrors the job status onto the entry-level ``status`` column too, so the
    source row reflects ingest progress. Unset args are skipped.
    """
    pool = _get_pool()
    sets: list[str] = ["updated_at = now()"]
    values: list[Any] = []

    def _set(col: str, val: Any, cast: str = "") -> None:
        values.append(val)
        sets.append(f"{col} = ${len(values)}{cast}")

    if job_id is not None:   _set("job_id", job_id)
    if job_type is not None: _set("job_type", job_type)
    if status is not None:
        _set("job_status", status)
        _set("status", _JOB_TO_KNOWLEDGE_STATUS.get(status, status))
    if message is not None:  _set("job_message", message[:2000])
    if error is not None:    _set("job_error", error[:2000])
    if counts is not None:   _set("job_counts", json.dumps(counts), "::jsonb")
    if started:
        sets.append("job_started_at = now()")
        sets.append("job_finished_at = NULL")
    if finished:
        sets.append("job_finished_at = now()")
    values.append(knowledge_id)
    sql = f"UPDATE {_KNOWLEDGE_TABLE} SET {', '.join(sets)} WHERE id = ${len(values)}"
    async with pool.acquire() as conn:
        await conn.execute(sql, *values)


async def get_knowledge_by_job(job_id: str) -> dict[str, Any] | None:
    """Look up the git_repo knowledge row whose latest job is ``job_id`` (job view)."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_KNOWLEDGE_JOB_SELECT_COLS} FROM {_KNOWLEDGE_TABLE} WHERE job_id = $1",
            job_id,
        )
    return _knowledge_job_row_to_dict(row) if row else None


async def list_git_repo_jobs(collection_name: str) -> list[dict[str, Any]]:
    """List git_repo sources for a collection as job-shaped dicts (latest job each)."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_KNOWLEDGE_JOB_SELECT_COLS} FROM {_KNOWLEDGE_TABLE}"
            f" WHERE collection_name = $1 AND source_type = 'git_repo'"
            f" ORDER BY created_at DESC",
            collection_name,
        )
    return [_knowledge_job_row_to_dict(r) for r in rows]


async def upsert_git_repo_knowledge(
    collection_name: str,
    github_url: str,
    *,
    branch: str | None = None,
    languages: str | None = None,
    build_graph: bool = False,
) -> dict[str, Any]:
    """Create or update the ``git_repo`` knowledge source for a repo URL.

    Called from the existing repo-ingest endpoint so a code repository is recorded
    as a knowledge source (the repo inputs that used to live on em_collections).
    Keyed by (collection_name, repo_github_url): re-ingesting the same repo updates
    the existing row rather than creating a duplicate.
    """
    pool = _get_pool()
    async with pool.acquire() as conn:
        existing = await conn.fetchrow(
            f"SELECT id FROM {_KNOWLEDGE_TABLE}"
            f" WHERE collection_name = $1 AND source_type = 'git_repo' AND repo_github_url = $2",
            collection_name, github_url,
        )
        if existing is not None:
            row = await conn.fetchrow(
                f"""
                UPDATE {_KNOWLEDGE_TABLE}
                SET repo_branch = $1, repo_languages = $2, repo_build_graph = $3, updated_at = now()
                WHERE id = $4
                RETURNING {_KNOWLEDGE_SELECT_COLS}
                """,
                branch, languages, bool(build_graph), existing["id"],
            )
            return _knowledge_row_to_dict(row)
    return await create_knowledge(
        collection_name,
        {
            "source_type": "git_repo",
            "repo_github_url": github_url,
            "repo_branch": branch,
            "repo_languages": languages,
            "repo_build_graph": build_graph,
        },
    )


async def delete_knowledge(knowledge_id: str) -> bool:
    """Delete a knowledge source; metadata + file rows cascade via FK."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute(
            f"DELETE FROM {_KNOWLEDGE_TABLE} WHERE id = $1", knowledge_id
        )
    try:
        return int(res.split()[-1]) > 0
    except (ValueError, IndexError):
        return False


# ── Knowledge metadata (1:1 with em_knowledge) ─────────────────────────
async def get_knowledge_metadata(knowledge_id: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_KNOWLEDGE_META_SELECT_COLS} FROM {_KNOWLEDGE_META_TABLE}"
            f" WHERE knowledge_id = $1",
            knowledge_id,
        )
    return _knowledge_meta_row_to_dict(row) if row else None


async def update_knowledge_metadata(
    knowledge_id: str, patch: dict[str, Any]
) -> dict[str, Any] | None:
    """Patch the metadata row shared by all files of a knowledge source."""
    pool = _get_pool()
    _EDITABLE = (
        "document_description", "language", "content_type", "source_system",
        "domain", "client", "regulation", "product_version", "confidentiality",
        "document_permission", "upload_source", "source_preset", "amends_existing",
        "llm_ocr_override", "skip_image_url_vectorisation", "apply_pii_scrubbing",
    )
    _JSONB = ("metadata_tags", "share_to")
    fields: list[str] = []
    values: list[Any] = []
    for k in _EDITABLE:
        if k in patch:
            fields.append(f"{k} = ${len(values) + 1}")
            values.append(patch[k])
    for k in _JSONB:
        if k in patch:
            fields.append(f"{k} = ${len(values) + 1}::jsonb")
            values.append(json.dumps(patch[k] if patch[k] is not None else []))
    if not fields:
        return await get_knowledge_metadata(knowledge_id)
    fields.append("updated_at = now()")
    values.append(knowledge_id)
    sql = (
        f"UPDATE {_KNOWLEDGE_META_TABLE} SET {', '.join(fields)}"
        f" WHERE knowledge_id = ${len(values)} RETURNING {_KNOWLEDGE_META_SELECT_COLS}"
    )
    async with pool.acquire() as conn:
        row = await conn.fetchrow(sql, *values)
    return _knowledge_meta_row_to_dict(row) if row else None


# ── Per-file ingestion status ──────────────────────────────────────────
async def list_knowledge_files(knowledge_id: str) -> list[dict[str, Any]]:
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_KNOWLEDGE_FILE_SELECT_COLS} FROM {_KNOWLEDGE_FILES_TABLE}"
            f" WHERE knowledge_id = $1 ORDER BY created_at",
            knowledge_id,
        )
    return [_knowledge_file_row_to_dict(r) for r in rows]


async def get_knowledge_file(file_id: str) -> dict[str, Any] | None:
    pool = _get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_KNOWLEDGE_FILE_SELECT_COLS} FROM {_KNOWLEDGE_FILES_TABLE}"
            f" WHERE id = $1",
            file_id,
        )
    return _knowledge_file_row_to_dict(row) if row else None


async def update_file_ingestion_status(
    file_id: str,
    status: str,
    *,
    error: str | None = None,
    chunks_count: int | None = None,
    upstream_result: Any = None,
) -> dict[str, Any] | None:
    """Update one file's ingestion status and refresh its parent's rollup.

    Stamps ``completed_at`` when ``status`` is terminal (completed/failed).
    """
    pool = _get_pool()
    sets = ["ingestion_status = $1", "updated_at = now()"]
    values: list[Any] = [status]
    if error is not None:
        sets.append(f"error_message = ${len(values) + 1}")
        values.append(error[:2000])
    if chunks_count is not None:
        sets.append(f"chunks_count = ${len(values) + 1}")
        values.append(chunks_count)
    if upstream_result is not None:
        sets.append(f"upstream_result = ${len(values) + 1}::jsonb")
        values.append(json.dumps(upstream_result))
    if status in _FILE_TERMINAL:
        sets.append("completed_at = now()")
    values.append(file_id)
    sql = (
        f"UPDATE {_KNOWLEDGE_FILES_TABLE} SET {', '.join(sets)}"
        f" WHERE id = ${len(values)} RETURNING {_KNOWLEDGE_FILE_SELECT_COLS}"
    )
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(sql, *values)
            if row is None:
                return None
            await _recompute_knowledge_status(conn, row["knowledge_id"])
    return _knowledge_file_row_to_dict(row)
