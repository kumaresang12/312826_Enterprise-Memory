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

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, field_validator

from .. import store
from ..crypto import SecretEncryptionError
from ..notifications import (
    notification_context_from_headers,
    publish_status_notification,
)
from ..upstream import UpstreamError, get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["collections"])

_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


# ── Schemas ───────────────────────────────────────────────────────────
class MetadataField(BaseModel):
    key: str
    required: bool = False
    source: Literal["system", "tenant"] = "tenant"


class CollectionCreate(BaseModel):
    name: str = Field(..., description="Permanent collection identifier")
    description: str = ""
    visibility: Literal["private", "public"] = "private"
    document_types: list[str] = Field(default_factory=list)
    metadata_fields: list[MetadataField] = Field(default_factory=list)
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


class KnowledgeFileItem(BaseModel):
    """A single file under a knowledge source, with its own ingestion status."""
    id: str | None = None
    file_name: str
    content_type: str | None = None
    file_size: int | None = None
    ingestion_status: str = "pending"
    error_message: str | None = None
    chunks_count: int | None = None
    completed_at: str | None = None


class DocumentUploadOut(BaseModel):
    """A knowledge source for a collection (file upload, directory link, API/MCP
    connector, or git repo) plus its shared metadata.

    Returned by the existing ``/files`` and ``/uploads`` endpoints. Source kind is
    given by ``source_type``; ``files`` carries per-file ingestion status. The raw
    connector secret is never returned — only ``has_auth_token``.
    """
    id: str
    collection_id: str
    collection: str
    source_type: Literal[
        "file_upload", "directory_link", "api_connector", "mcp_connector", "git_repo"
    ] = "file_upload"
    description: str = ""
    files: list[KnowledgeFileItem] = Field(default_factory=list)
    # Link to directories
    directory_provider: str | None = None
    directory_url: str | None = None
    # API connector
    connector: str | None = None
    base_url: str | None = None
    auth_type: str | None = None
    sync_mode: str | None = None
    # MCP connector
    mcp_server_name: str | None = None
    endpoint_url: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    # Code repository (git_repo)
    repo_github_url: str = ""
    repo_branch: str = ""
    repo_languages: str = ""
    repo_build_graph: bool = False
    has_auth_token: bool = False
    # Shared metadata (Metadata / Access control / Source tagging / Versioning)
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
    llm_ocr_override: bool | None = None
    skip_image_url_vectorisation: bool = False
    apply_pii_scrubbing: bool = False
    share_to: list[str] = Field(default_factory=list)
    upload_source: str | None = None
    source_preset: str | None = None
    amends_existing: bool = False
    # Lifecycle (entry-level rollup of per-file ingestion status)
    upload_status: str = "pending"
    created_at: str | None = None
    updated_at: str | None = None


class KnowledgeMetadataOut(BaseModel):
    """Shared metadata of a knowledge source (Metadata / Access control /
    Source tagging / Versioning). The same shape for every source type."""
    knowledge_id: str
    document_description: str = ""
    metadata_tags: list[str] = Field(default_factory=list)
    language: str | None = None
    content_type: str | None = None
    source_system: str | None = None
    domain: str | None = None
    client: str | None = None
    regulation: str | None = None
    product_version: str | None = None
    confidentiality: str | None = None
    document_permission: str = "private"
    share_to: list[str] = Field(default_factory=list)
    upload_source: str | None = None
    source_preset: str | None = None
    amends_existing: bool = False
    llm_ocr_override: bool | None = None
    skip_image_url_vectorisation: bool = False
    apply_pii_scrubbing: bool = False
    created_at: str | None = None
    updated_at: str | None = None


class KnowledgeMetadataUpdate(BaseModel):
    """Patch body for the single metadata endpoint (any knowledge source type)."""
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


def _file_items(file_rows: list[dict[str, Any]]) -> list[KnowledgeFileItem]:
    return [
        KnowledgeFileItem(
            id=f.get("id"),
            file_name=f.get("file_name") or "",
            content_type=f.get("content_type"),
            file_size=f.get("file_size"),
            ingestion_status=f.get("ingestion_status") or "pending",
            error_message=f.get("error_message"),
            chunks_count=f.get("chunks_count"),
            completed_at=f.get("completed_at"),
        )
        for f in file_rows
    ]


async def _detail_out(
    rec: dict[str, Any], collection_id: str, collection_name: str
) -> DocumentUploadOut:
    """Assemble the full knowledge-source view from the three knowledge tables."""
    meta = await store.get_knowledge_metadata(rec["id"]) or {}
    files = await store.list_knowledge_files(rec["id"])
    return DocumentUploadOut(
        id=rec["id"],
        collection_id=collection_id,
        collection=collection_name,
        source_type=rec.get("source_type") or "file_upload",
        description=rec.get("description") or "",
        files=_file_items(files),
        directory_provider=rec.get("directory_provider"),
        directory_url=rec.get("directory_url"),
        connector=rec.get("connector"),
        base_url=rec.get("base_url"),
        auth_type=rec.get("auth_type"),
        sync_mode=rec.get("sync_mode"),
        mcp_server_name=rec.get("mcp_server_name"),
        endpoint_url=rec.get("endpoint_url"),
        capabilities=rec.get("capabilities") or [],
        repo_github_url=rec.get("repo_github_url") or "",
        repo_branch=rec.get("repo_branch") or "",
        repo_languages=rec.get("repo_languages") or "",
        repo_build_graph=bool(rec.get("repo_build_graph", False)),
        has_auth_token=bool(rec.get("has_auth_token")),
        document_description=meta.get("document_description") or "",
        metadata_tags=meta.get("metadata_tags") or [],
        language=meta.get("language"),
        content_type=meta.get("content_type"),
        source_system=meta.get("source_system"),
        document_permission=meta.get("document_permission") or "private",
        domain=meta.get("domain"),
        client=meta.get("client"),
        regulation=meta.get("regulation"),
        product_version=meta.get("product_version"),
        confidentiality=meta.get("confidentiality"),
        llm_ocr_override=meta.get("llm_ocr_override"),
        skip_image_url_vectorisation=bool(meta.get("skip_image_url_vectorisation", False)),
        apply_pii_scrubbing=bool(meta.get("apply_pii_scrubbing", False)),
        share_to=meta.get("share_to") or [],
        upload_source=meta.get("upload_source"),
        source_preset=meta.get("source_preset"),
        amends_existing=bool(meta.get("amends_existing", False)),
        upload_status=rec.get("status") or "pending",
        created_at=rec.get("created_at"),
        updated_at=rec.get("updated_at"),
    )


# Node ``type`` strings cognee emits for chunked source documents. We
# count distinct ``file_path`` values across these types to derive the
# document count; everything else that isn't a chunk/document is treated
# as an entity. Lower-cased for case-insensitive matching.
# ``codefile`` is the per-file node the structural ``/codify`` path emits
# (graph_builder.CodeFile) — counted as a document so codified collections
# report a non-zero document count (and therefore a non-zero trust score).
_CHUNK_TYPES = {"documentchunk", "textchunk", "chunk"}
_DOCUMENT_TYPES = {
    "document", "textdocument", "pdfdocument", "audiodocument", "imagedocument",
    "codefile",
}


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


async def _enrich(base: CollectionOut, rec: dict[str, Any]) -> DatasetOut:
    """Enrich a merged collection record with live graph stats + derived signals.

    Stats degrade silently to zero counts when the dataset hasn't been
    cognified yet or the upstream graph fetch fails.
    """
    if rec.get("cognify_status") == "succeeded":
        stats = await _collect_stats(rec["name"])
    else:
        stats = {"documents": 0, "chunks": 0, "entities": 0, "edges": 0, "nodes": 0}
    return DatasetOut(
        **base.model_dump(),
        stats=DatasetStats(**stats),
        trust=_derive_trust(rec.get("cognify_status"), stats),
        health=_derive_health(rec.get("cognify_status"), stats),
    )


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
        async with sem:
            return await _enrich(base, rec)

    return await asyncio.gather(*[_one(r) for r in records])


@router.get("/collections/{collection_id}", response_model=DatasetOut)
async def read_collection(collection_id: str) -> DatasetOut:
    rec = await _require_by_id(collection_id)
    upstream_ids = await _index_upstream()
    base = _merge(rec, upstream_ids.get(rec["name"]))
    return await _enrich(base, rec)


@router.patch("/collections/{collection_id}", response_model=CollectionOut)
async def update_collection(collection_id: str, payload: CollectionUpdate) -> CollectionOut:
    rec = await _require_by_id(collection_id)
    patch = payload.model_dump(exclude_unset=True)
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
    files: list[UploadFile] | None = File(None),
    source_type: Literal[
        "file_upload", "directory_link", "api_connector", "mcp_connector"
    ] = Form("file_upload"),
    description: str = Form(""),
    # Link to directories
    directory_provider: str | None = Form(None),
    directory_url: str | None = Form(None),
    # API connector
    connector: str | None = Form(None),
    base_url: str | None = Form(None),
    auth_type: str | None = Form(None),
    sync_mode: str | None = Form(None),
    # MCP connector
    mcp_server_name: str | None = Form(None),
    endpoint_url: str | None = Form(None),
    capabilities: str = Form(""),
    # Shared secret (API key/token or MCP auth token) — stored encrypted
    auth_token: str | None = Form(None),
) -> DocumentUploadOut:
    """Add a knowledge source to a collection (the 'Add knowledge' source step).

    ``source_type`` selects the kind:
      * ``file_upload`` (default) — attach the uploaded ``files``; each becomes an
        ``em_knowledge_files`` row with its own ingestion status. Files are proxied
        to upstream Cognee as one ``/add`` call.
      * ``directory_link`` — SharePoint/Confluence/Drive (``directory_*``).
      * ``api_connector`` — Confluence/ServiceNow/… (``connector``/``base_url``/
        ``auth_type``/``sync_mode`` + ``auth_token``).
      * ``mcp_connector`` — ``mcp_server_name``/``endpoint_url``/``capabilities`` +
        ``auth_token``.

    (Code repositories are added via ``POST /collections/{id}/repos``.)
    The ``auth_token`` is stored encrypted and never returned. Descriptive metadata
    (description/tags/classification/access/versioning) is set separately via the
    single metadata endpoint ``PATCH /api/v1/knowledge/{knowledge_id}/metadata``.
    """
    rec = await _require_by_id(collection_id)
    name = rec["name"]

    file_payloads: list[tuple[str, bytes, str]] = []
    files_meta: list[dict[str, Any]] = []
    for f in files or []:
        data = await f.read()
        file_payloads.append(
            (f.filename or "upload.bin", data, f.content_type or "application/octet-stream")
        )
        files_meta.append({
            "filename": f.filename or "upload.bin",
            "content_type": f.content_type or "application/octet-stream",
            "size": len(data),
        })

    if source_type == "file_upload" and not files_meta:
        raise HTTPException(status_code=400, detail="file_upload requires at least one file")

    import json as _json

    def _parse_list(raw: str) -> list[str]:
        if not raw:
            return []
        try:
            parsed = _json.loads(raw)
            return parsed if isinstance(parsed, list) else [raw]
        except ValueError:
            return [s.strip() for s in raw.split(",") if s.strip()]

    capabilities_list = _parse_list(capabilities)

    knowledge_data = {
        "source_type": source_type,
        "description": description,
        "directory_provider": directory_provider,
        "directory_url": directory_url,
        "connector": connector,
        "base_url": base_url,
        "auth_type": auth_type,
        "sync_mode": sync_mode,
        "mcp_server_name": mcp_server_name,
        "endpoint_url": endpoint_url,
        "capabilities": capabilities_list,
        "auth_token": auth_token,
    }

    try:
        created = await store.create_knowledge(name, knowledge_data, files=files_meta)
    except SecretEncryptionError as exc:
        # No/invalid EM_SECRET_ENCRYPTION_KEY — fail closed rather than store plaintext.
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    knowledge_id = created["id"]

    # Only file uploads are proxied to upstream now; connector/directory sync is
    # handled out of band (the source config is persisted for the sync worker).
    if source_type == "file_upload":
        file_rows = await store.list_knowledge_files(knowledge_id)
        try:
            result = await get_upstream().add_files(name, file_payloads)
        except UpstreamError as exc:
            for fr in file_rows:
                await store.update_file_ingestion_status(fr["id"], "failed", error=exc.detail)
            raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
        # One upstream /add covers the whole batch — mark each file completed.
        for fr in file_rows:
            await store.update_file_ingestion_status(fr["id"], "completed", upstream_result=result)

    fresh = await store.get_knowledge(knowledge_id)
    assert fresh is not None
    return await _detail_out(fresh, collection_id, name)


@router.get("/collections/{collection_id}/uploads", response_model=list[DocumentUploadOut])
async def list_uploads(collection_id: str) -> list[DocumentUploadOut]:
    """List every knowledge source for a collection (files, directory links, connectors, repos)."""
    rec = await _require_by_id(collection_id)
    rows = await store.list_knowledge_for_collection(rec["name"])
    return [await _detail_out(r, collection_id, rec["name"]) for r in rows]


@router.get("/collections/{collection_id}/uploads/{upload_id}", response_model=DocumentUploadOut)
async def get_upload(collection_id: str, upload_id: str) -> DocumentUploadOut:
    """Get a single knowledge source (with per-file ingestion status and metadata)."""
    rec = await _require_by_id(collection_id)
    row = await store.get_knowledge(upload_id)
    if row is None or row["collection_name"] != rec["name"]:
        raise HTTPException(status_code=404, detail=f"upload {upload_id!r} not found")
    return await _detail_out(row, collection_id, rec["name"])


def _metadata_out(meta: dict[str, Any]) -> KnowledgeMetadataOut:
    return KnowledgeMetadataOut(**{k: meta.get(k) for k in KnowledgeMetadataOut.model_fields})


# ── Single metadata endpoint (shared by every knowledge source type) ────
@router.get("/knowledge/{knowledge_id}/metadata", response_model=KnowledgeMetadataOut)
async def get_knowledge_metadata(knowledge_id: str) -> KnowledgeMetadataOut:
    """Read the shared metadata of any knowledge source (file/connector/directory/repo)."""
    meta = await store.get_knowledge_metadata(knowledge_id)
    if meta is None:
        raise HTTPException(status_code=404, detail=f"knowledge {knowledge_id!r} not found")
    return _metadata_out(meta)


@router.patch("/knowledge/{knowledge_id}/metadata", response_model=KnowledgeMetadataOut)
async def update_knowledge_metadata(
    knowledge_id: str, payload: KnowledgeMetadataUpdate
) -> KnowledgeMetadataOut:
    """Set/update the shared metadata of any knowledge source.

    Works the same for file uploads, connectors, directory links, and git repos —
    the descriptive metadata schema is identical across all source types.
    """
    patch = payload.model_dump(exclude_unset=True)
    updated = await store.update_knowledge_metadata(knowledge_id, patch)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"knowledge {knowledge_id!r} not found")
    return _metadata_out(updated)


@router.post("/collections/{collection_id}/cognify", status_code=202)
async def cognify_collection(
    collection_id: str,
    request: Request,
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
    notify_ctx = notification_context_from_headers(request.headers)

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
            await publish_status_notification(
                workflow="cognify",
                collection_id=collection_id,
                collection_name=n,
                status="succeeded",
                context=notify_ctx,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("background cognify %s failed: %s", n, exc)
            await store.set_cognify_status(
                n, "failed", error=f"{type(exc).__name__}: {exc}"[:500], finished=True,
            )
            await publish_status_notification(
                workflow="cognify",
                collection_id=collection_id,
                collection_name=n,
                status="failed",
                error=str(exc),
                context=notify_ctx,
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
