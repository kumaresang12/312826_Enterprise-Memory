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


def _new_external_id() -> str:
    return f"{_ID_PREFIX}{secrets.randbelow(1_000_000):06d}"

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
_TABLE: str = '"em".em_collections'  # set in init_store()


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
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_status      TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_started_at  TIMESTAMPTZ;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_finished_at TIMESTAMPTZ;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS cognify_error       TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS external_id         TEXT;
ALTER TABLE {schema}.em_collections ADD COLUMN IF NOT EXISTS ontology_keys       JSONB NOT NULL DEFAULT '[]'::jsonb;
CREATE UNIQUE INDEX IF NOT EXISTS em_collections_external_id_uq
    ON {schema}.em_collections (external_id);
"""

_SELECT_COLS = (
    "external_id AS id, name, description, visibility, document_types, metadata_fields,"
    " created_at, updated_at,"
    " cognify_status, cognify_started_at, cognify_finished_at, cognify_error,"
    " ontology_keys"
)


def _utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    d = dict(row)
    for k in ("document_types", "metadata_fields", "ontology_keys"):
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
    global _pool, _TABLE
    if _pool is not None:
        return
    dsn = settings.local_db_dsn
    schema = _validate_ident(settings.local_db_schema)
    _TABLE = f'"{schema}".em_collections'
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
                         document_types, metadata_fields)
                    VALUES ($1, $2, $3, $4, $5::jsonb, $6::jsonb)
                    RETURNING {_SELECT_COLS}
                    """,
                    name,
                    new_id,
                    record.get("description", "") or "",
                    record.get("visibility", "private"),
                    json.dumps(record.get("document_types") or []),
                    json.dumps(record.get("metadata_fields") or []),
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


async def set_ontology_keys(name: str, keys: list[str]) -> None:
    """Overwrite the full ontology_keys list for a collection."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            f"UPDATE {_TABLE} SET ontology_keys = $1::jsonb, updated_at = now() WHERE name = $2",
            json.dumps(keys),
            name,
        )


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
