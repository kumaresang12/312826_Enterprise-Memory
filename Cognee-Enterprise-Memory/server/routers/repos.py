"""Code-repo ingestion for a collection — via the upstream proxy.

EM stays a thin HTTP proxy to the upstream cognee server. This router
adds code repositories to a collection WITHOUT importing the cognee
SDK: it clones the repo in EM's own process (GitPython only), walks the
source files, and uploads them through the SAME upstream ``/add`` +
``/cognify`` connection that ``routers/collections.py`` uses for
documents. So documents and code land in the SAME dataset
(``collection.name``), share one cognify, and EM needs neither the
cognee venv nor the LiteLLM patches.

Endpoints (all under ``/api/v1``):

* ``POST /collections/{id}/repos``           — start a repo ingest
* ``GET  /collections/{id}/repos/{job_id}``  — job status snapshot
* ``GET  /collections/{id}/repos``           — list a collection's jobs

Everything else (cognify, graph, datasets/trust, search) is reused
unchanged from ``routers/collections.py`` since it all operates on the
dataset named ``collection.name`` — and code now lives in that same
dataset.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr, field_validator

from .. import store
from ..config import settings
from ..notifications import (
    notification_context_from_headers,
    publish_status_notification,
)
from ..upstream import UpstreamError, get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["repos"])

# Hold strong references to detached background tasks so the event loop
# doesn't garbage-collect a running ingest mid-flight.
_BG_TASKS: set[asyncio.Task] = set()

# Live, fine-grained job progress (coarse transitions are mirrored to
# Postgres via store.*). Keyed by job_id; one process, workers=1.
_JOBS: dict[str, "_RepoJob"] = {}

# Source extension -> a text content-type so the upstream loader treats
# the upload as text. Anything not listed falls back to text/plain.
_CTYPE_BY_EXT = {
    "py": "text/x-python",
    "js": "text/javascript",
    "jsx": "text/javascript",
    "ts": "text/x-typescript",
    "tsx": "text/x-typescript",
    "java": "text/x-java-source",
}


@dataclass
class _RepoJob:
    """In-memory progress for a single repo ingest."""

    job_id: str
    collection_id: str
    dataset_name: str
    source: str | None
    knowledge_id: str | None = None  # git_repo em_knowledge row this job belongs to
    notify_context: dict[str, str] = field(default_factory=dict)
    status: str = "queued"           # queued|running|success|failed
    message: str = ""
    error: str | None = None
    files_seen: int = 0
    files_uploaded: int = 0
    skipped: list[str] = field(default_factory=list)
    cognify_status: str = "skipped"  # skipped|running|success|failed
    cognify_message: str = ""

    def counts(self) -> dict[str, Any]:
        return {
            "files_seen": self.files_seen,
            "files_uploaded": self.files_uploaded,
            "skipped": len(self.skipped),
            "cognify": {
                "status": self.cognify_status,
                "message": self.cognify_message,
            },
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "collection_name": self.dataset_name,
            "source": self.source,
            "status": self.status,
            "message": self.message,
            "error": self.error,
            "counts": self.counts(),
            "skipped_samples": self.skipped[:25],
        }


# ── Schemas ───────────────────────────────────────────────────────────
class RepoIngestRequest(BaseModel):
    """Body for ``POST /collections/{id}/repos``.

    The dataset is always the collection's name, so the caller never
    passes it. Exactly one of ``github_url`` / ``local_path`` must be
    set.
    """

    github_url: str | None = Field(
        default=None,
        description="HTTPS GitHub URL (https://github.com/org/repo). Cloned shallowly.",
    )
    github_token: SecretStr | None = Field(
        default=None,
        description=(
            "Per-call GitHub PAT for private repos. Overrides "
            "EM_CODE_GITHUB_TOKEN. Memory-only — never logged or stored."
        ),
        repr=False,
    )
    local_path: str | None = Field(
        default=None,
        description="Filesystem path to an already-checked-out repo (alternative to github_url).",
    )
    branch: str | None = Field(
        default=None, description="Branch / tag / commit to check out after clone."
    )
    languages: list[str] | None = Field(
        default=None,
        description="Override of the file-extension allow-list (py, js, jsx, ts, tsx, java).",
    )
    paths: list[str] | None = Field(
        default=None, description="Optional subset of repo-relative directories to walk."
    )
    excludes: list[str] | None = Field(
        default=None, description="Extra directory names to skip (merged with built-ins)."
    )
    run_cognify: bool = Field(
        default=False,
        description=(
            "When true, runs /cognify on the dataset after the source files are "
            "uploaded (builds the Entity/Summary graph over docs + code together)."
        ),
    )

    @field_validator("languages", "paths", "excludes", mode="before")
    @classmethod
    def _normalise_list(cls, value: object) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, str):
            parts = [p.strip() for p in value.split(",") if p.strip()]
            return parts or None
        if isinstance(value, (list, tuple)):
            parts = [str(v).strip() for v in value if str(v).strip()]
            return parts or None
        raise ValueError("Expected a list of strings or a comma-separated string.")


async def _require_by_id(collection_id: str) -> dict[str, Any]:
    rec = await store.get_by_id(collection_id)
    if not rec:
        raise HTTPException(
            status_code=404, detail=f"collection id {collection_id!r} not found"
        )
    return rec


# ── Ingest worker ─────────────────────────────────────────────────────
def _ctype_for(ext: str) -> str:
    return _CTYPE_BY_EXT.get(ext.lower(), "text/plain")


async def _persist(job: "_RepoJob") -> None:
    # Job state lives on the git_repo em_knowledge row. local_path repos (no
    # github_url) have no knowledge row, so persistence is skipped — live
    # in-memory _JOBS still serves status while the process is up.
    if not job.knowledge_id:
        return
    await store.set_knowledge_job(
        job.knowledge_id,
        status=job.status,
        message=job.message[:2000],
        counts=job.counts(),
        error=job.error,
        finished=job.status in ("success", "failed"),
    )


async def _run_ingest(job: "_RepoJob", req: RepoIngestRequest) -> None:
    """Clone -> walk -> upstream /add (batched) -> optional /cognify."""
    # Imported here (not at module load) so a missing GitPython surfaces
    # as a clean job failure rather than blocking app boot.
    from ..code.services import repo_loader

    job.status = "running"
    job.message = "cloning repository"
    await _persist(job)

    token = req.github_token.get_secret_value() if req.github_token else None
    languages = req.languages or list(settings.code_default_languages)
    repo = None
    try:
        repo = await asyncio.to_thread(
            repo_loader.clone_or_open,
            req.github_url,
            req.local_path,
            req.branch,
            token,
        )

        job.message = "walking source files"
        await _persist(job)
        entries = await asyncio.to_thread(
            lambda: list(
                repo_loader.walk_source_files(
                    repo, languages, req.paths, req.excludes
                )
            )
        )
        job.files_seen = repo.files_seen
        job.skipped = list(repo.skipped)

        if not entries:
            job.status = "failed"
            job.error = (
                "no source files matched the language allow-list "
                f"({', '.join(languages)}) — check `languages`/`paths`."
            )
            job.message = "no files to upload"
            await _persist(job)
            return

        backend = get_upstream()
        batch_size = max(1, settings.code_upload_batch_size)
        batch: list[tuple[str, bytes, str]] = []

        async def _flush() -> None:
            if not batch:
                return
            await backend.add_files(job.dataset_name, batch)
            job.files_uploaded += len(batch)
            job.message = f"uploaded {job.files_uploaded}/{len(entries)} files"
            await _persist(job)
            batch.clear()

        for entry in entries:
            batch.append(
                (
                    entry.relative_path,
                    entry.source.encode("utf-8", errors="replace"),
                    _ctype_for(entry.extension),
                )
            )
            if len(batch) >= batch_size:
                await _flush()
        await _flush()

        if req.run_cognify:
            job.cognify_status = "running"
            job.message = "cognify running"
            await _persist(job)
            await store.set_cognify_status(
                job.dataset_name, "running", started=True
            )
            try:
                await backend.cognify(job.dataset_name)
            except UpstreamError as exc:
                job.cognify_status = "failed"
                job.cognify_message = f"{exc.status}: {exc}"[:500]
                await store.set_cognify_status(
                    job.dataset_name, "failed",
                    error=str(exc)[:1000], finished=True,
                )
                await publish_status_notification(
                    workflow="cognify",
                    collection_id=job.collection_id,
                    collection_name=job.dataset_name,
                    status="failed",
                    error=str(exc),
                    counts=job.counts(),
                    context=job.notify_context,
                )
            else:
                job.cognify_status = "success"
                job.cognify_message = "cognify complete"
                await store.set_cognify_status(
                    job.dataset_name, "succeeded", finished=True
                )
                await publish_status_notification(
                    workflow="cognify",
                    collection_id=job.collection_id,
                    collection_name=job.dataset_name,
                    status="succeeded",
                    counts=job.counts(),
                    context=job.notify_context,
                )

        job.status = "success"
        job.message = (
            f"uploaded {job.files_uploaded} source file(s)"
            + (f"; cognify {job.cognify_status}" if req.run_cognify else "")
        )
        await _persist(job)

    except UpstreamError as exc:
        logger.exception("[REPOS] upstream error for job %s", job.job_id)
        job.status = "failed"
        job.error = f"upstream {exc.status}: {exc}"[:1000]
        job.message = "upload failed"
        await _persist(job)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[REPOS] job %s crashed", job.job_id)
        job.status = "failed"
        job.error = f"{exc.__class__.__name__}: {exc}"[:1000]
        job.message = "ingest failed"
        await _persist(job)
    finally:
        if repo is not None:
            try:
                await asyncio.to_thread(repo_loader.cleanup_clone, repo)
            except Exception:  # noqa: BLE001
                logger.warning("[REPOS] clone cleanup failed for %s", job.job_id)


# ── Repo ingestion ────────────────────────────────────────────────────
@router.post("/collections/{collection_id}/repos", status_code=202)
async def ingest_repo(
    collection_id: str, payload: RepoIngestRequest, request: Request
) -> dict[str, Any]:
    """Start a repo ingest into the collection's dataset.

    Clones the repo in-process, then uploads its source files through
    the upstream ``/add`` proxy (optionally ``/cognify`` after). Returns
    202 immediately with a ``job_id``; poll
    ``GET /collections/{id}/repos/{job_id}``.
    """
    rec = await _require_by_id(collection_id)
    name = rec["name"]

    if payload.github_url and payload.local_path:
        raise HTTPException(
            status_code=400, detail="Pass either github_url OR local_path, not both."
        )
    if not payload.github_url and not payload.local_path:
        raise HTTPException(
            status_code=400, detail="One of github_url or local_path is required."
        )

    job_id = secrets_token()
    source = payload.github_url or payload.local_path
    job = _RepoJob(
        job_id=job_id,
        collection_id=collection_id,
        dataset_name=name,
        source=source,
        notify_context=notification_context_from_headers(request.headers),
    )
    _JOBS[job_id] = job

    # Record the repository as a git_repo knowledge source (the repo inputs that
    # used to live on em_collections) and track the ingest job ON that row. The
    # GitHub PAT is never persisted. The returned knowledge_id lets the caller
    # attach metadata via PATCH /api/v1/knowledge/{knowledge_id}/metadata.
    knowledge_id: str | None = None
    if payload.github_url:
        try:
            languages_str = ",".join(payload.languages) if payload.languages else None
            knowledge = await store.upsert_git_repo_knowledge(
                name, payload.github_url,
                branch=payload.branch,
                languages=languages_str,
                build_graph=payload.run_cognify,
            )
            knowledge_id = knowledge.get("id")
            job.knowledge_id = knowledge_id
            await store.set_knowledge_job(
                knowledge_id, job_id=job_id, job_type="repo",
                status="queued", message="queued for ingestion", started=True,
            )
        except Exception:  # noqa: BLE001
            logger.warning("[REPOS] failed to persist git_repo knowledge for %s", name)

    task = asyncio.create_task(_run_ingest(job, payload))
    _BG_TASKS.add(task)
    task.add_done_callback(_BG_TASKS.discard)

    return {
        "id": collection_id,
        "collection": name,
        "job_id": job_id,
        "knowledge_id": knowledge_id,
        "status": "queued",
        "run_cognify": payload.run_cognify,
        "status_url": f"/api/v1/collections/{collection_id}/repos/{job_id}",
    }


@router.get("/collections/{collection_id}/repos/{job_id}")
async def repo_job_status(collection_id: str, job_id: str) -> dict[str, Any]:
    """Status snapshot for a repo ingest job.

    Prefers the live in-memory job (fine-grained progress); falls back
    to the persisted job state on the git_repo ``em_knowledge`` row.
    """
    rec = await _require_by_id(collection_id)

    live = _JOBS.get(job_id)
    if live is not None and live.dataset_name == rec["name"]:
        return {"id": collection_id, "collection": rec["name"], **live.to_dict()}

    persisted = await store.get_knowledge_by_job(job_id)
    if persisted is None or persisted["collection_name"] != rec["name"]:
        raise HTTPException(
            status_code=404,
            detail=f"repo job {job_id!r} not found for collection {collection_id!r}",
        )
    return {"id": collection_id, "collection": rec["name"], **persisted}


@router.get("/collections/{collection_id}/repos")
async def list_collection_repos(collection_id: str) -> list[dict[str, Any]]:
    """List the git_repo sources (latest ingest job each) for this collection."""
    rec = await _require_by_id(collection_id)
    return await store.list_git_repo_jobs(rec["name"])


def secrets_token() -> str:
    """Short, URL-safe, collision-resistant job id."""
    import secrets

    return "repo-" + secrets.token_hex(8)
