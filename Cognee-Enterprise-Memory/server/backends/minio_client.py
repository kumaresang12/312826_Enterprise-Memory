"""Async-friendly MinIO wrapper for ontology file storage.

Uses the sync ``minio`` client wrapped in ``asyncio.to_thread`` so it
integrates cleanly with the rest of the async stack without pulling in
aiobotocore. All public functions are ``async``; callers never touch the
sync client directly.

Lifecycle
---------
Call ``init_minio()`` once at app startup (inside ``_lifespan``).
The bucket is created if it does not exist. Subsequent calls are no-ops.
"""
from __future__ import annotations

import io
import logging
from asyncio import to_thread
from typing import Any

from minio import Minio  # type: ignore[import-untyped]
from minio.error import S3Error  # type: ignore[import-untyped]

from ..config import settings

logger = logging.getLogger(__name__)

_client: Minio | None = None


def _get_client() -> Minio:
    if _client is None:
        raise RuntimeError("MinIO client not initialised — call init_minio() at app startup")
    return _client


def _sync_init() -> None:
    global _client
    _client = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_use_ssl,
    )
    bucket = settings.minio_bucket_ontologies
    if not _client.bucket_exists(bucket):
        _client.make_bucket(bucket)
        logger.info("created MinIO bucket %r", bucket)
    else:
        logger.info("MinIO bucket %r already exists", bucket)


async def init_minio() -> None:
    """Create the MinIO client and ensure the ontology bucket exists. Idempotent.

    Skipped (non-fatal) when MinIO credentials are not configured so the
    service can start in local/dev mode without object storage.
    """
    if _client is not None:
        return
    if not settings.minio_access_key or not settings.minio_secret_key:
        logger.warning(
            "MinIO credentials not set (MINIO_ACCESS_KEY / MINIO_SECRET_KEY) — "
            "ontology object storage disabled; configure credentials to enable"
        )
        return
    try:
        await to_thread(_sync_init)
        logger.info("MinIO client ready — endpoint=%s bucket=%s", settings.minio_endpoint, settings.minio_bucket_ontologies)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "MinIO init failed (%s) — ontology object storage disabled. "
            "Set MINIO_ENDPOINT / MINIO_ACCESS_KEY / MINIO_SECRET_KEY to enable.",
            exc,
        )


def _sync_put(key: str, data: bytes) -> None:
    _get_client().put_object(
        settings.minio_bucket_ontologies,
        key,
        io.BytesIO(data),
        length=len(data),
        content_type="application/octet-stream",
    )


def _sync_get(key: str) -> bytes:
    response = _get_client().get_object(settings.minio_bucket_ontologies, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def _sync_delete(key: str) -> None:
    try:
        _get_client().remove_object(settings.minio_bucket_ontologies, key)
    except S3Error as exc:
        if exc.code != "NoSuchKey":
            raise


def _sync_delete_prefix(prefix: str) -> None:
    client = _get_client()
    objects = client.list_objects(settings.minio_bucket_ontologies, prefix=prefix, recursive=True)
    for obj in objects:
        client.remove_object(settings.minio_bucket_ontologies, obj.object_name)


async def put_object(key: str, data: bytes) -> None:
    """Store ``data`` at ``key`` in the ontology bucket."""
    await to_thread(_sync_put, key, data)


async def get_object_bytes(key: str) -> bytes:
    """Fetch the bytes stored at ``key`` from the ontology bucket."""
    return await to_thread(_sync_get, key)


async def delete_object(key: str) -> None:
    """Delete ``key`` from the ontology bucket. No-op if the key does not exist."""
    await to_thread(_sync_delete, key)


async def delete_prefix(prefix: str) -> None:
    """Delete all objects whose key starts with ``prefix``. Used for collection cleanup."""
    await to_thread(_sync_delete_prefix, prefix)
