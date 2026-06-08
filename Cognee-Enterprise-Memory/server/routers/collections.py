"""Collections + knowledge-graph HTTP API.

Talks DIRECTLY to upstream Cognee — no proxy hop. Local JSON store
holds the rich collection metadata (description, visibility, etc.)
that upstream Cognee doesn't track natively.
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator

from .. import store
from ..upstream import UpstreamError, get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["collections"])

_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


# ── Schemas ───────────────────────────────────────────────────────────
class MetadataField(BaseModel):
    key: str
    required: bool = False
    source: Literal["system", "tenant"] = "tenant"


class CollectionPermission(BaseModel):
    email: str
    permission: Literal["admin", "user", "read"] = "user"


class CollectionCreate(BaseModel):
    name: str = Field(..., description="Permanent collection identifier")
    description: str = ""
    visibility: Literal["private", "public"] = "private"
    document_types: list[str] = Field(default_factory=list)
    metadata_fields: list[MetadataField] = Field(default_factory=list)
    chunking_strategy: Literal["token_based", "section_based"] = "token_based"
    chunk_size_tokens: int = Field(500, ge=1, le=10000)
    chunk_overlap_tokens: int = Field(100, ge=0, le=10000)
    embedding_model: str = "text-embedding-ada-002"
    embedding_update_mode: Literal["update_new", "update_all"] = "update_new"
    retrieval_search_strategy: list[str] = Field(
        default_factory=lambda: ["section_based_topfiles", "knn", "keyword"]
    )
    llm_ocr: bool = False
    old_file_threshold_days: int = Field(730, ge=1, le=36500)
    data_retention_policy: str = "expiry_365_auto_archive_90d"
    retention_default_expiry_days: int = Field(365, ge=1, le=36500)
    retention_auto_archive_after_days: int = Field(7, ge=0, le=36500)
    retention_expiry_warning_days: int = Field(7, ge=0, le=36500)
    retention_cold_document_threshold_days: int = Field(90, ge=0, le=36500)
    retention_unarchive_extend_days: int = Field(14, ge=0, le=36500)
    retention_enable_auto_archiving: bool = True
    parent_collection_id: str | None = None
    permissions: list[CollectionPermission] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _valid_name(cls, v: str) -> str:
        if not _NAME_RE.match(v):
            raise ValueError(
                "name must be 1-80 chars of letters, digits, hyphen, or underscore"
            )
        return v


class CollectionOut(BaseModel):
    id: str | None = None  # public identifier: ``EM-DS-NNNNNN``
    name: str
    description: str = ""
    visibility: Literal["private", "public"] = "private"
    document_types: list[str] = Field(default_factory=list)
    metadata_fields: list[MetadataField] = Field(default_factory=list)
    chunking_strategy: Literal["token_based", "section_based"] = "token_based"
    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 100
    embedding_model: str = "text-embedding-ada-002"
    previous_embedding_model: str | None = None
    embedding_updated_at: str | None = None
    embedding_update_mode: Literal["update_new", "update_all"] = "update_new"
    retrieval_search_strategy: list[str] = Field(
        default_factory=lambda: ["section_based_topfiles", "knn", "keyword"]
    )
    llm_ocr: bool = False
    old_file_threshold_days: int = 730
    data_retention_policy: str = "expiry_365_auto_archive_90d"
    retention_default_expiry_days: int = 365
    retention_auto_archive_after_days: int = 7
    retention_expiry_warning_days: int = 7
    retention_cold_document_threshold_days: int = 90
    retention_unarchive_extend_days: int = 14
    retention_enable_auto_archiving: bool = True
    parent_collection_id: str | None = None
    permissions: list[dict] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
    upstream_id: str | None = None
    upstream_status: Literal["registered", "pending"] = "pending"
    cognify_status: Literal["running", "succeeded", "failed"] | None = None
    cognify_started_at: str | None = None
    cognify_finished_at: str | None = None
    cognify_error: str | None = None


class CollectionUpdate(BaseModel):
    description: str | None = None
    visibility: Literal["private", "public"] | None = None
    document_types: list[str] | None = None
    metadata_fields: list[MetadataField] | None = None
    chunking_strategy: Literal["token_based", "section_based"] | None = None
    chunk_size_tokens: int | None = Field(default=None, ge=1, le=10000)
    chunk_overlap_tokens: int | None = Field(default=None, ge=0, le=10000)
    embedding_model: str | None = None
    embedding_update_mode: Literal["update_new", "update_all"] | None = None
    retrieval_search_strategy: list[str] | None = None
    llm_ocr: bool | None = None
    old_file_threshold_days: int | None = Field(default=None, ge=1, le=36500)
    data_retention_policy: str | None = None
    retention_default_expiry_days: int | None = Field(default=None, ge=1, le=36500)
    retention_auto_archive_after_days: int | None = Field(default=None, ge=0, le=36500)
    retention_expiry_warning_days: int | None = Field(default=None, ge=0, le=36500)
    retention_cold_document_threshold_days: int | None = Field(default=None, ge=0, le=36500)
    retention_unarchive_extend_days: int | None = Field(default=None, ge=0, le=36500)
    retention_enable_auto_archiving: bool | None = None
    parent_collection_id: str | None = None
    permissions: list[CollectionPermission] | None = None


class DocumentUploadOut(BaseModel):
    id: str
    collection_id: str
    collection: str
    files: list[dict] = Field(default_factory=list)
    document_description: str = ""
    metadata_tags: list[str] = Field(default_factory=list)
    language: str | None = None
    content_type: str | None = None
    source_system: str | None = None
    document_permission: str = "private"
    domain: str | None = None
    client: str | None = None
    regulation: str | None = None
    product_version: str | None = None
    confidentiality: str | None = None
    chunking_strategy_override: str | None = None
    llm_ocr_override: bool | None = None
    skip_image_url_vectorisation: bool = False
    apply_pii_scrubbing: bool = False
    share_to: list[str] = Field(default_factory=list)
    upload_source: str | None = None
    source_preset: str | None = None
    amends_existing: bool = False
    upload_status: str = "pending"
    created_at: str | None = None
    updated_at: str | None = None


class DocumentUploadUpdate(BaseModel):
    document_description: str | None = None
    metadata_tags: list[str] | None = None
    language: str | None = None
    content_type: str | None = None
    source_system: str | None = None
    document_permission: str | None = None
    domain: str | None = None
    client: str | None = None
    regulation: str | None = None
    product_version: str | None = None
    confidentiality: str | None = None
    chunking_strategy_override: str | None = None
    llm_ocr_override: bool | None = None
    skip_image_url_vectorisation: bool | None = None
    apply_pii_scrubbing: bool | None = None
    share_to: list[str] | None = None
    upload_source: str | None = None
    source_preset: str | None = None
    amends_existing: bool | None = None


# ── Helpers ───────────────────────────────────────────────────────────
async def _index_upstream() -> dict[str, str]:
    """name -> upstream UUID."""
    try:
        rows = await get_upstream().list_datasets()
    except UpstreamError as exc:
        logger.warning("upstream list_datasets failed: %s", exc)
        return {}
    return {str(r["name"]): str(r["id"]) for r in rows if r.get("name") and r.get("id")}


def _merge(record: dict[str, Any], upstream_id: str | None) -> CollectionOut:
    return CollectionOut(
        id=record.get("id"),
        name=record["name"],
        description=record.get("description", ""),
        visibility=record.get("visibility", "private"),
        document_types=record.get("document_types") or [],
        metadata_fields=record.get("metadata_fields") or [],
        chunking_strategy=record.get("chunking_strategy") or "token_based",
        chunk_size_tokens=record.get("chunk_size_tokens") or 500,
        chunk_overlap_tokens=record.get("chunk_overlap_tokens") or 100,
        embedding_model=record.get("embedding_model") or "text-embedding-ada-002",
        previous_embedding_model=record.get("previous_embedding_model"),
        embedding_updated_at=record.get("embedding_updated_at"),
        embedding_update_mode=record.get("embedding_update_mode") or "update_new",
        retrieval_search_strategy=record.get("retrieval_search_strategy") or ["section_based_topfiles", "knn", "keyword"],
        llm_ocr=bool(record.get("llm_ocr", False)),
        old_file_threshold_days=record.get("old_file_threshold_days") or 730,
        data_retention_policy=record.get("data_retention_policy") or "expiry_365_auto_archive_90d",
        retention_default_expiry_days=record.get("retention_default_expiry_days") or 365,
        retention_auto_archive_after_days=record.get("retention_auto_archive_after_days") or 7,
        retention_expiry_warning_days=record.get("retention_expiry_warning_days") or 7,
        retention_cold_document_threshold_days=record.get("retention_cold_document_threshold_days") or 90,
        retention_unarchive_extend_days=record.get("retention_unarchive_extend_days") or 14,
        retention_enable_auto_archiving=bool(record.get("retention_enable_auto_archiving", True)),
        parent_collection_id=record.get("parent_collection_id"),
        permissions=record.get("permissions") or [],
        created_at=record.get("created_at"),
        updated_at=record.get("updated_at"),
        upstream_id=upstream_id,
        upstream_status="registered" if upstream_id else "pending",
        cognify_status=record.get("cognify_status"),
        cognify_started_at=record.get("cognify_started_at"),
        cognify_finished_at=record.get("cognify_finished_at"),
        cognify_error=record.get("cognify_error"),
    )


async def _require_by_id(collection_id: str) -> dict[str, Any]:
    """Resolve the public ``EM-DS-NNNNNN`` id to the stored record or 404."""
    rec = await store.get_by_id(collection_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"collection id {collection_id!r} not found")
    return rec


# Node ``type`` strings cognee emits for chunked source documents. We
# count distinct ``file_path`` values across these types to derive the
# document count; everything else that isn't a chunk/document is treated
# as an entity. Lower-cased for case-insensitive matching.
_CHUNK_TYPES = {"documentchunk", "textchunk", "chunk"}
_DOCUMENT_TYPES = {"document", "textdocument", "pdfdocument", "audiodocument", "imagedocument"}


async def _collect_stats(dataset_name: str) -> dict[str, int]:
    """Derive {documents, chunks, entities, edges} from the upstream graph.

    Returns zeros (not an error) when the graph hasn't been built yet or
    the upstream call fails — stats are advisory, not authoritative.
    """
    try:
        data = await get_upstream().get_graph_json(dataset_name)
    except Exception as exc:  # noqa: BLE001
        logger.debug("stats: get_graph_json(%s) failed: %s", dataset_name, exc)
        return {"documents": 0, "chunks": 0, "entities": 0, "edges": 0, "nodes": 0}
    sub = data.get("subgraph") or {}
    nodes = sub.get("nodes") or []
    edges = sub.get("edges") or []
    doc_paths: set[str] = set()
    chunks = 0
    entities = 0
    for n in nodes:
        t = str(n.get("type") or "").lower()
        if t in _CHUNK_TYPES:
            chunks += 1
            fp = n.get("file_path") or ""
            if fp:
                doc_paths.add(fp)
        elif t in _DOCUMENT_TYPES:
            fp = n.get("file_path") or n.get("id") or ""
            if fp:
                doc_paths.add(fp)
        else:
            entities += 1
    return {
        "documents": len(doc_paths),
        "chunks": chunks,
        "entities": entities,
        "edges": len(edges),
        "nodes": len(nodes),
    }


# ── Endpoints ─────────────────────────────────────────────────────────
@router.post("/collections", response_model=CollectionOut, status_code=201)
async def create_collection(payload: CollectionCreate) -> CollectionOut:
    """Create a new collection (local metadata only — upstream dataset
    is materialised on the first file upload)."""
    try:
        data = payload.model_dump()
        data["permissions"] = [p.model_dump() for p in payload.permissions]
        rec = await store.create(data)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _merge(rec, None)


@router.get("/collections", response_model=list[CollectionOut])
async def list_collections() -> list[CollectionOut]:
    """List all collections (local) joined with upstream dataset status."""
    upstream_ids = await _index_upstream()
    return [_merge(r, upstream_ids.get(r["name"])) for r in await store.list_all()]


class DatasetStats(BaseModel):
    documents: int = 0
    chunks: int = 0
    entities: int = 0
    edges: int = 0
    nodes: int = 0


class DatasetOut(CollectionOut):
    stats: DatasetStats = Field(default_factory=DatasetStats)
    # Heuristic 0–100 score derived from cognify state + graph density.
    # Replace with a real signal when one becomes available.
    trust: int = 0
    health: Literal["active", "review", "pending", "failed"] = "pending"


def _derive_trust(status: str | None, s: dict[str, int]) -> int:
    if status != "succeeded" or s.get("documents", 0) == 0:
        return 0
    base = 70
    density = s["entities"] / max(1, s["documents"])
    return max(0, min(99, base + int(min(25, density * 1.5))))


def _derive_health(status: str | None, s: dict[str, int]) -> str:
    if status == "failed":
        return "failed"
    if status == "succeeded":
        return "active" if s.get("entities", 0) > 0 else "review"
    return "pending"


@router.get("/datasets", response_model=list[DatasetOut])
async def list_datasets() -> list[DatasetOut]:
    """List collections enriched with live graph stats and a derived trust score.

    Stats are fetched concurrently per dataset (bounded) by re-using
    ``_collect_stats``. Failures degrade silently to zero counts.
    """
    upstream_ids = await _index_upstream()
    records = await store.list_all()
    sem = asyncio.Semaphore(5)

    async def _one(rec: dict[str, Any]) -> DatasetOut:
        base = _merge(rec, upstream_ids.get(rec["name"]))
        if rec.get("cognify_status") == "succeeded":
            async with sem:
                stats = await _collect_stats(rec["name"])
        else:
            stats = {"documents": 0, "chunks": 0, "entities": 0, "edges": 0, "nodes": 0}
        return DatasetOut(
            **base.model_dump(),
            stats=DatasetStats(**stats),
            trust=_derive_trust(rec.get("cognify_status"), stats),
            health=_derive_health(rec.get("cognify_status"), stats),
        )

    return await asyncio.gather(*[_one(r) for r in records])


@router.get("/collections/{collection_id}", response_model=CollectionOut)
async def read_collection(collection_id: str) -> CollectionOut:
    rec = await _require_by_id(collection_id)
    upstream_ids = await _index_upstream()
    return _merge(rec, upstream_ids.get(rec["name"]))


@router.patch("/collections/{collection_id}", response_model=CollectionOut)
async def update_collection(collection_id: str, payload: CollectionUpdate) -> CollectionOut:
    rec = await _require_by_id(collection_id)
    patch = payload.model_dump(exclude_unset=True)
    if "permissions" in patch and patch["permissions"] is not None:
        patch["permissions"] = [p.model_dump() if hasattr(p, "model_dump") else p for p in patch["permissions"]]
    if patch.get("parent_collection_id") == collection_id:
        raise HTTPException(status_code=400, detail="parent_collection_id cannot equal collection id")
    if not patch:
        upstream_ids = await _index_upstream()
        return _merge(rec, upstream_ids.get(rec["name"]))
    try:
        updated = await store.update(rec["name"], patch)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"collection id {collection_id!r} not found") from exc
    upstream_ids = await _index_upstream()
    return _merge(updated, upstream_ids.get(updated["name"]))


@router.delete("/collections/{collection_id}")
async def delete_collection(
    background: BackgroundTasks,
    collection_id: str,
    purge_upstream: bool = Query(
        True,
        description="Also delete the dataset (files, chunks, graph) from upstream Cognee.",
    ),
    wait_upstream: bool = Query(
        False,
        description="Block until upstream delete completes. Default false; cleanup runs in background.",
    ),
) -> dict[str, Any]:
    rec = await _require_by_id(collection_id)
    name = rec["name"]

    upstream_deleted: bool | None = False
    upstream_queued = False

    if purge_upstream:
        if wait_upstream:
            try:
                upstream_deleted = await get_upstream().delete_dataset(name)
            except UpstreamError as exc:
                raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
        else:
            async def _bg_delete(n: str) -> None:
                try:
                    ok = await get_upstream().delete_dataset(n)
                    logger.info("background upstream delete %s -> %s", n, ok)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("background upstream delete %s failed: %s", n, exc)
            background.add_task(_bg_delete, name)
            upstream_queued = True
            upstream_deleted = None

    local_deleted = await store.delete(name)
    return {
        "id": collection_id,
        "collection": name,
        "local_deleted": local_deleted,
        "upstream_deleted": upstream_deleted,
        "upstream_queued": upstream_queued,
    }


@router.post("/collections/{collection_id}/files", response_model=DocumentUploadOut)
async def upload_files(
    collection_id: str,
    files: list[UploadFile] = File(...),
    document_description: str = Form(""),
    metadata_tags: str = Form(""),
    language: str | None = Form(None),
    content_type_field: str | None = Form(None, alias="content_type"),
    source_system: str | None = Form(None),
    document_permission: str = Form("private"),
    domain: str | None = Form(None),
    client: str | None = Form(None),
    regulation: str | None = Form(None),
    product_version: str | None = Form(None),
    confidentiality: str | None = Form(None),
    chunking_strategy_override: str | None = Form(None),
    llm_ocr_override: bool | None = Form(None),
    skip_image_url_vectorisation: bool = Form(False),
    apply_pii_scrubbing: bool = Form(False),
    share_to: str = Form(""),
    upload_source: str | None = Form(None),
    source_preset: str | None = Form(None),
    amends_existing: bool = Form(False),
) -> DocumentUploadOut:
    """Upload one or more files to a collection with metadata.

    All files in the request share the same metadata fields.
    The upload record is persisted to ``em_collection_uploads`` before
    proxying to upstream Cognee.
    """
    rec = await _require_by_id(collection_id)
    name = rec["name"]

    file_payloads = []
    files_meta = []
    for f in files:
        data = await f.read()
        file_payloads.append(
            (f.filename or "upload.bin", data, f.content_type or "application/octet-stream")
        )
        files_meta.append({
            "filename": f.filename or "upload.bin",
            "content_type": f.content_type or "application/octet-stream",
            "size": len(data),
        })

    tags = [t.strip() for t in metadata_tags.split(",") if t.strip()] if metadata_tags else []

    import json as _json
    share_to_list: list[str] = []
    if share_to:
        try:
            parsed = _json.loads(share_to)
            share_to_list = parsed if isinstance(parsed, list) else [share_to]
        except ValueError:
            share_to_list = [s.strip() for s in share_to.split(",") if s.strip()]

    upload_data = {
        "files": files_meta,
        "document_description": document_description,
        "metadata_tags": tags,
        "language": language,
        "content_type": content_type_field,
        "source_system": source_system,
        "document_permission": document_permission,
        "domain": domain,
        "client": client,
        "regulation": regulation,
        "product_version": product_version,
        "confidentiality": confidentiality,
        "chunking_strategy_override": chunking_strategy_override,
        "llm_ocr_override": llm_ocr_override,
        "skip_image_url_vectorisation": skip_image_url_vectorisation,
        "apply_pii_scrubbing": apply_pii_scrubbing,
        "share_to": share_to_list,
        "upload_source": upload_source,
        "source_preset": source_preset,
        "amends_existing": amends_existing,
    }

    upload_rec = await store.create_upload_record(name, upload_data)
    upload_id = upload_rec["id"]

    try:
        result = await get_upstream().add_files(name, file_payloads)
    except UpstreamError as exc:
        await store.update_upload_status(upload_id, "failed", {"error": exc.detail})
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc

    await store.update_upload_status(upload_id, "completed", result)
    fresh = await store.get_upload_record(upload_id)
    assert fresh is not None
    return DocumentUploadOut(
        id=fresh["id"],
        collection_id=collection_id,
        collection=name,
        **{k: fresh[k] for k in DocumentUploadOut.model_fields if k not in ("id", "collection_id", "collection")},
    )


@router.get("/collections/{collection_id}/uploads", response_model=list[DocumentUploadOut])
async def list_uploads(collection_id: str) -> list[DocumentUploadOut]:
    """List all upload records for a collection."""
    rec = await _require_by_id(collection_id)
    rows = await store.list_uploads_for_collection(rec["name"])
    return [
        DocumentUploadOut(
            id=r["id"],
            collection_id=collection_id,
            collection=rec["name"],
            **{k: r[k] for k in DocumentUploadOut.model_fields if k not in ("id", "collection_id", "collection")},
        )
        for r in rows
    ]


@router.get("/collections/{collection_id}/uploads/{upload_id}", response_model=DocumentUploadOut)
async def get_upload(collection_id: str, upload_id: str) -> DocumentUploadOut:
    """Get a single upload record."""
    rec = await _require_by_id(collection_id)
    row = await store.get_upload_record(upload_id)
    if row is None or row["collection_name"] != rec["name"]:
        raise HTTPException(status_code=404, detail=f"upload {upload_id!r} not found")
    return DocumentUploadOut(
        id=row["id"],
        collection_id=collection_id,
        collection=rec["name"],
        **{k: row[k] for k in DocumentUploadOut.model_fields if k not in ("id", "collection_id", "collection")},
    )


@router.patch("/collections/{collection_id}/uploads/{upload_id}", response_model=DocumentUploadOut)
async def update_upload(
    collection_id: str,
    upload_id: str,
    payload: DocumentUploadUpdate,
) -> DocumentUploadOut:
    """Update mutable metadata fields of an upload record."""
    rec = await _require_by_id(collection_id)
    row = await store.get_upload_record(upload_id)
    if row is None or row["collection_name"] != rec["name"]:
        raise HTTPException(status_code=404, detail=f"upload {upload_id!r} not found")
    patch = payload.model_dump(exclude_unset=True)
    updated = await store.update_upload_metadata(upload_id, patch)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"upload {upload_id!r} not found")
    return DocumentUploadOut(
        id=updated["id"],
        collection_id=collection_id,
        collection=rec["name"],
        **{k: updated[k] for k in DocumentUploadOut.model_fields if k not in ("id", "collection_id", "collection")},
    )


@router.post("/collections/{collection_id}/cognify", status_code=202)
async def cognify_collection(
    collection_id: str,
    background: BackgroundTasks,
) -> dict[str, Any]:
    """Kick off a knowledge-graph build in the background.

    Returns 202 immediately. Poll ``GET /collections/{id}/cognify/status``
    until ``cognify_status`` is ``succeeded`` or ``failed``.
    """
    rec = await _require_by_id(collection_id)
    name = rec["name"]
    if rec.get("cognify_status") == "running":
        raise HTTPException(
            status_code=409,
            detail=f"cognify already running for {collection_id!r} (started {rec.get('cognify_started_at')})",
        )

    await store.set_cognify_status(name, "running", error=None, started=True)

    async def _run(n: str) -> None:
        try:
            result = await get_upstream().cognify(n)
            logger.info("background cognify %s succeeded: %s", n, str(result)[:200])
            from ..config import settings as _s
            if _s.run_improve_after_cognify:
                try:
                    imp = await get_upstream().improve(n)
                    logger.info("background improve %s succeeded: %s", n, str(imp)[:200])
                except Exception as iexc:  # noqa: BLE001
                    logger.warning("background improve %s failed (non-fatal): %s", n, iexc)
            await store.set_cognify_status(n, "succeeded", error=None, finished=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("background cognify %s failed: %s", n, exc)
            await store.set_cognify_status(
                n, "failed", error=f"{type(exc).__name__}: {exc}"[:500], finished=True,
            )

    background.add_task(_run, name)
    fresh = await store.get(name)
    return {
        "id": collection_id,
        "collection": name,
        "status": "running",
        "started_at": (fresh or {}).get("cognify_started_at"),
        "finished_at": None,
        "error": None,
        "stats": None,
        "poll": f"/api/v1/collections/{collection_id}/cognify/status",
    }


@router.get("/collections/{collection_id}/cognify/status")
async def cognify_status(collection_id: str) -> dict[str, Any]:
    """Poll this endpoint while a cognify run is in progress.

    Once ``status == 'succeeded'`` the response also carries a ``stats``
    block ``{documents, chunks, entities, edges, nodes}`` derived from
    the freshly-built upstream graph. While ``running`` or on ``failed``
    runs ``stats`` is ``null``.
    """
    rec = await _require_by_id(collection_id)
    status = rec.get("cognify_status")
    stats = await _collect_stats(rec["name"]) if status == "succeeded" else None
    return {
        "id":          collection_id,
        "collection":  rec["name"],
        "status":      status,
        "started_at":  rec.get("cognify_started_at"),
        "finished_at": rec.get("cognify_finished_at"),
        "error":       rec.get("cognify_error"),
        "stats":       stats,
    }


@router.get("/collections/{collection_id}/graph")
async def load_graph(
    collection_id: str,
    max_nodes: int = Query(500, ge=1, le=5000),
) -> dict[str, Any]:
    """Return the knowledge graph for the collection as {subgraph:{nodes,edges}}."""
    rec = await _require_by_id(collection_id)
    try:
        data = await get_upstream().get_graph_json(rec["name"])
    except UpstreamError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    sub = data["subgraph"]
    if len(sub["nodes"]) > max_nodes:
        keep = {n["id"] for n in sub["nodes"][:max_nodes]}
        sub["nodes"] = sub["nodes"][:max_nodes]
        sub["edges"] = [e for e in sub["edges"] if e["source"] in keep and e["target"] in keep]
    return data


@router.get("/collections/{collection_id}/graph/html")
async def load_graph_html(collection_id: str) -> Any:
    """Raw upstream visualize HTML (iframe fallback if JSON extraction failed)."""
    from fastapi.responses import HTMLResponse

    rec = await _require_by_id(collection_id)
    try:
        html = await get_upstream().get_graph_html(rec["name"])
    except UpstreamError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    return HTMLResponse(html)
