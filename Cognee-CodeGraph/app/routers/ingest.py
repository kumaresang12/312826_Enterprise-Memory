"""POST /api/v1/code/ingest + GET /api/v1/code/jobs/{job_id}.

Ingestion is long-running (clone + parse + summarise + embed can be
minutes on a medium repo) so the API is fully async — the POST
returns immediately with a ``job_id``, and the client polls
``/jobs/{job_id}`` for progress.

Job state lives in :data:`app.dependencies.JOBS`. Restarts drop
history; that's fine for a POC since the resulting cognee dataset
persists independently of the job registry.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request

from app.dependencies import JOBS
from app.models.requests import IngestRequest
from app.models.responses import IngestJobAccepted, JobStatus
from app.services import ingest_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["ingest"])


@router.post(
    "/ingest",
    response_model=IngestJobAccepted,
    status_code=202,
    summary="Start an async repo-to-graph ingestion job.",
)
async def ingest(req: IngestRequest, request: Request) -> IngestJobAccepted:
    """Validate inputs, register the job, fire-and-forget the worker.

    Status mapping:
      * 400 — missing/conflicting source (need exactly one of
              github_url / local_path).
      * 202 — accepted; poll ``/jobs/{job_id}`` for progress.
    """
    if bool(req.github_url) == bool(req.local_path):
        raise HTTPException(
            status_code=400,
            detail=(
                "Provide exactly one of `github_url` or `local_path`. "
                f"Got github_url={req.github_url!r}, "
                f"local_path={req.local_path!r}."
            ),
        )

    state = ingest_pipeline.create_job(req)
    logger.info(
        "[INGEST] accepted job_id=%s dataset=%s "
        "source=%s",
        state.job_id,
        req.dataset_name,
        req.github_url or req.local_path,
    )

    # Detached task; errors are captured on the JobState, not raised
    # to the loop. We don't await this — the worker drives the work
    # asynchronously while the client polls.
    asyncio.create_task(ingest_pipeline.run_job(state.job_id, req))

    base_url = str(request.base_url).rstrip("/")
    return IngestJobAccepted(
        job_id=state.job_id,
        dataset_name=req.dataset_name,
        status_url=f"{base_url}/api/v1/code/jobs/{state.job_id}",
    )


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str) -> JobStatus:
    """Snapshot of one ingest job.

    Status mapping:
      * 404 — unknown job_id.
      * 200 — current job state (queued / running / success / failed).
    """
    state = JOBS.get(job_id)
    if state is None:
        raise HTTPException(
            status_code=404, detail=f"job_id={job_id!r} not found"
        )
    return JobStatus.model_validate(state.to_dict())
