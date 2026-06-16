"""Structural code-graph ingestion for a collection (``/codify``).

The complement to ``routers/repos.py``. Where ``/repos`` uploads source
files as plain text documents (semantic graph via cognify), ``/codify``
builds a PRECISE structural graph — files, classes, functions, imports,
calls, inheritance, tests, API routes, config keys — entirely SDK-free:

    POST /collections/{id}/codify
      ├─ 1. EM clones the git repo IN ITS OWN PROCESS (GitPython, no SDK)
      ├─ 2. EM walks source files (language allow-list + size/count caps)
      ├─ 3. EM tree-sitter-parses each file -> ParsedFile (no SDK)
      ├─ 4. EM resolves symbols -> JSON node/edge dicts (graph_builder)
      └─ 5. EM POSTs the JSON to upstream /api/v1/code/datapoints
            which rebuilds cognee DataPoints + add_data_points (SDK)

Both paths write into the SAME owner-scoped dataset (``collection.name``)
so documents and code share one graph. EM never imports cognee.

Endpoints (all under ``/api/v1``):

* ``POST /collections/{id}/codify``           — start a structural ingest
* ``GET  /collections/{id}/codify/{job_id}``  — job status snapshot
* ``GET  /collections/{id}/codify``           — list a collection's jobs
"""
from __future__ import annotations

import asyncio
import logging
import secrets
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr, field_validator

from .. import store
from ..backends import BackendError
from ..config import settings
from ..notifications import (
    notification_context_from_headers,
    publish_status_notification,
)
from ..upstream import get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["codify"])

# Strong refs to detached background tasks so the loop doesn't GC them.
_BG_TASKS: set[asyncio.Task] = set()

# Live, fine-grained job progress (mirrored coarsely to Postgres).
_JOBS: dict[str, "_CodifyJob"] = {}

# Parse fan-out cap. tree-sitter is CPU-bound + holds the GIL, so more
# than a small handful of threads is wasted RAM.
_PARSE_CONCURRENCY = 4


@dataclass
class _CodifyJob:
    """In-memory progress for a single structural-codify ingest."""

    job_id: str
    collection_id: str
    dataset_name: str
    source: str | None
    knowledge_id: str | None = None   # git_repo em_knowledge row this job belongs to
    notify_context: dict[str, str] = field(default_factory=dict)
    status: str = "queued"            # queued|running|success|failed
    message: str = ""
    error: str | None = None
    files_seen: int = 0
    files_parsed: int = 0
    skipped: list[str] = field(default_factory=list)
    nodes: int = 0
    edges: int = 0
    functions: int = 0
    classes: int = 0
    tests: int = 0
    routes: int = 0
    config_keys: int = 0
    summaries: int = 0
    # Relationship edges actually resolved within the repo. These are the
    # signal that the graph is "structural" (not just files + symbols):
    # imports (file->file), calls (fn->fn), inherits (class->class).
    imports: int = 0
    imports_unresolved: int = 0
    calls: int = 0
    calls_unresolved: int = 0
    inherits: int = 0
    reads_config: int = 0

    def counts(self) -> dict[str, Any]:
        return {
            "files_seen": self.files_seen,
            "files_parsed": self.files_parsed,
            "skipped": len(self.skipped),
            "nodes": self.nodes,
            "edges": self.edges,
            "functions": self.functions,
            "classes": self.classes,
            "imports": self.imports,
            "imports_unresolved": self.imports_unresolved,
            "calls": self.calls,
            "calls_unresolved": self.calls_unresolved,
            "inherits": self.inherits,
            "tests": self.tests,
            "routes": self.routes,
            "config_keys": self.config_keys,
            "reads_config": self.reads_config,
            "summaries": self.summaries,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "collection_name": self.dataset_name,
            "job_type": "codify",
            "source": self.source,
            "status": self.status,
            "message": self.message,
            "error": self.error,
            "counts": self.counts(),
            "skipped_samples": self.skipped[:25],
        }


# ── Schema ────────────────────────────────────────────────────────────
class CodifyRequest(BaseModel):
    """Body for ``POST /collections/{id}/codify``.

    The dataset is always the collection's name, so the caller never
    passes it. Exactly one of ``github_url`` / ``local_path`` must be set.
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
    run_summaries: bool = Field(
        default=False,
        description=(
            "When true, the upstream wrapper also runs summarize_code over the "
            "CodeFile nodes (populates the CodeSummary vector index for "
            "natural-language code retrieval)."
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


async def _persist(job: "_CodifyJob") -> None:
    # Job state lives on the git_repo em_knowledge row (no row for local_path).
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


# ── Parse phase (CPU-bound, threaded) ─────────────────────────────────
def _parse_entries(entries: list) -> list:
    """Synchronous: dispatch each file to its tree-sitter adapter.

    Runs on worker threads (called via ``asyncio.to_thread``). Returns
    only ``ParsedFile``s that actually defined something (functions or
    classes) so empty/__init__-style files don't bloat the graph.
    """
    from ..code.services import language_adapters as la

    parsed = []
    for entry in entries:
        adapter = la.get_adapter(entry.extension)
        if adapter is None:
            continue
        try:
            pf = adapter.parse(entry.relative_path, entry.source)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[CODIFY] adapter %s failed on %s: %s",
                adapter.language_name, entry.relative_path, exc,
            )
            continue
        if pf is not None and (pf.functions or pf.classes):
            parsed.append(pf)
    return parsed


# ── Ingest worker ─────────────────────────────────────────────────────
async def _run_codify(job: "_CodifyJob", req: CodifyRequest) -> None:
    """Clone -> walk -> tree-sitter parse -> graph_builder -> upstream."""
    # Imported here so a missing GitPython / tree-sitter surfaces as a
    # clean job failure rather than blocking app boot.
    from ..code.services import graph_builder, repo_loader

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
            job.message = "no files to parse"
            await _persist(job)
            return

        job.message = f"parsing {len(entries)} source files (tree-sitter)"
        await _persist(job)
        parsed = await asyncio.to_thread(_parse_entries, entries)
        job.files_parsed = len(parsed)

        if not parsed:
            job.status = "failed"
            job.error = (
                "parsed 0 files with definitions — the matched files had no "
                "functions/classes our adapters recognise."
            )
            job.message = "nothing to build"
            await _persist(job)
            return

        job.message = "building graph (symbol resolution)"
        await _persist(job)
        build = await asyncio.to_thread(
            graph_builder.build_graph,
            job.dataset_name,
            req.github_url or req.local_path,
            parsed,
        )
        job.nodes = len(build.nodes)
        job.edges = len(build.edges)
        job.functions = build.counts_functions
        job.classes = build.counts_classes
        job.imports = build.counts_imports_resolved
        job.imports_unresolved = build.counts_imports_unresolved
        job.calls = build.counts_calls_resolved
        job.calls_unresolved = build.counts_calls_unresolved
        job.inherits = build.counts_inherits_resolved
        job.reads_config = build.counts_reads_config
        job.tests = build.counts_tests
        job.routes = build.counts_routes
        job.config_keys = build.counts_config_keys

        job.message = (
            f"writing {job.nodes} nodes + {job.edges} edges to upstream"
        )
        await _persist(job)
        result = await get_upstream().add_data_points(
            job.dataset_name,
            build.nodes,
            build.edges,
            run_summaries=req.run_summaries,
        )
        if isinstance(result, dict):
            job.summaries = int(result.get("summaries", 0) or 0)

        job.status = "success"
        job.message = (
            f"structural graph ready — {job.nodes} nodes, {job.edges} edges "
            f"({job.imports} imports, {job.calls} calls, {job.inherits} inherits); "
            f"{job.functions} functions, {job.classes} classes, "
            f"{job.tests} tests, {job.routes} routes, "
            f"{job.config_keys} config keys"
            + (f"; {job.summaries} summaries" if req.run_summaries else "")
        )
        await _persist(job)
        await publish_status_notification(
            workflow="codify",
            collection_id=job.collection_id,
            collection_name=job.dataset_name,
            status=job.status,
            counts=job.counts(),
            context=job.notify_context,
        )

    except BackendError as exc:
        logger.exception("[CODIFY] upstream error for job %s", job.job_id)
        job.status = "failed"
        job.error = f"upstream {exc.status}: {exc.detail}"[:1000]
        job.message = "upstream write failed"
        await _persist(job)
        await publish_status_notification(
            workflow="codify",
            collection_id=job.collection_id,
            collection_name=job.dataset_name,
            status=job.status,
            error=job.error,
            counts=job.counts(),
            context=job.notify_context,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("[CODIFY] job %s crashed", job.job_id)
        job.status = "failed"
        job.error = f"{exc.__class__.__name__}: {exc}"[:1000]
        job.message = "codify failed"
        await _persist(job)
        await publish_status_notification(
            workflow="codify",
            collection_id=job.collection_id,
            collection_name=job.dataset_name,
            status=job.status,
            error=job.error,
            counts=job.counts(),
            context=job.notify_context,
        )
    finally:
        # Open the stats/trust gate on success ONLY: the datasets/collection
        # endpoints collect graph stats when cognify_status == "succeeded".
        # We only ever UPGRADE to "succeeded" here — never downgrade — so a
        # failed codify can't wipe the stats of a collection whose documents
        # were already cognified (mixed files + repo collections). Best-effort.
        if job.status == "success":
            try:
                await store.set_cognify_status(
                    job.dataset_name, "succeeded", finished=True
                )
            except Exception:  # noqa: BLE001
                logger.warning(
                    "[CODIFY] could not update cognify_status for %s", job.job_id
                )
        if repo is not None:
            try:
                await asyncio.to_thread(repo_loader.cleanup_clone, repo)
            except Exception:  # noqa: BLE001
                logger.warning("[CODIFY] clone cleanup failed for %s", job.job_id)


# ── Endpoints ─────────────────────────────────────────────────────────
@router.post("/collections/{collection_id}/codify", status_code=202)
async def codify_repo(
    collection_id: str, payload: CodifyRequest, request: Request
) -> dict[str, Any]:
    """Start a structural code-graph ingest into the collection's dataset.

    Clones the repo in-process, tree-sitter-parses it, resolves symbols
    into JSON nodes/edges, and POSTs them to the upstream code wrapper.
    Returns 202 immediately with a ``job_id``; poll
    ``GET /collections/{id}/codify/{job_id}``.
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

    job_id = "codify-" + secrets.token_hex(8)
    source = payload.github_url or payload.local_path
    job = _CodifyJob(
        job_id=job_id,
        collection_id=collection_id,
        dataset_name=name,
        source=source,
        notify_context=notification_context_from_headers(request.headers),
    )
    _JOBS[job_id] = job

    # Record the repository as a git_repo knowledge source (same as the text
    # /repos path) and track the codify job ON that row. The GitHub PAT is never
    # persisted. ``build_graph`` maps to run_summaries for the structural path.
    knowledge_id: str | None = None
    if payload.github_url:
        try:
            languages_str = ",".join(payload.languages) if payload.languages else None
            knowledge = await store.upsert_git_repo_knowledge(
                name, payload.github_url,
                branch=payload.branch,
                languages=languages_str,
                build_graph=payload.run_summaries,
            )
            knowledge_id = knowledge.get("id")
            job.knowledge_id = knowledge_id
            await store.set_knowledge_job(
                knowledge_id, job_id=job_id, job_type="codify",
                status="queued", message="queued for structural ingestion", started=True,
            )
        except Exception:  # noqa: BLE001
            logger.warning("[CODIFY] failed to persist git_repo knowledge for %s", name)

    task = asyncio.create_task(_run_codify(job, payload))
    _BG_TASKS.add(task)
    task.add_done_callback(_BG_TASKS.discard)

    return {
        "id": collection_id,
        "collection": name,
        "job_id": job_id,
        "knowledge_id": knowledge_id,
        "status": "queued",
        "run_summaries": payload.run_summaries,
        "status_url": f"/api/v1/collections/{collection_id}/codify/{job_id}",
    }


@router.get("/collections/{collection_id}/codify/{job_id}")
async def codify_job_status(collection_id: str, job_id: str) -> dict[str, Any]:
    """Status snapshot for a codify job.

    Prefers the live in-memory job (fine-grained progress); falls back to
    the persisted job state on the git_repo ``em_knowledge`` row.
    """
    rec = await _require_by_id(collection_id)

    live = _JOBS.get(job_id)
    if live is not None and live.dataset_name == rec["name"]:
        return {"id": collection_id, "collection": rec["name"], **live.to_dict()}

    persisted = await store.get_knowledge_by_job(job_id)
    if persisted is None or persisted["collection_name"] != rec["name"]:
        raise HTTPException(
            status_code=404,
            detail=f"codify job {job_id!r} not found for collection {collection_id!r}",
        )
    return {"id": collection_id, "collection": rec["name"], **persisted}


@router.get("/collections/{collection_id}/codify")
async def list_collection_codify_jobs(collection_id: str) -> list[dict[str, Any]]:
    """List git_repo sources (latest codify/repo job each) for this collection."""
    rec = await _require_by_id(collection_id)
    jobs = await store.list_git_repo_jobs(rec["name"])
    return [j for j in jobs if j.get("job_type") == "codify"]
