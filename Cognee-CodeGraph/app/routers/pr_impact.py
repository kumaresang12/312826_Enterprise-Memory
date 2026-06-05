"""POST /api/v1/code/pr-impact — analyse a git diff against the graph.

Body: ``PrImpactRequest`` — accepts a unified diff OR a git ref pair
(local checkout / remote clone). The endpoint resolves the diff,
maps each changed hunk to overlapping symbols in the dataset's
graph, runs the same reverse-edge BFS as ``/impact``, and returns:

* ``changed_files`` — flat per-file breakdown with overlapping
  symbols (so the UI can show "this PR touches these N functions").
* ``seeds`` — every overlapping symbol that fed the BFS.
* ``impacted_files`` — non-seed files in the blast radius.
* ``subgraph`` — full evidence subgraph (seeds + impacted nodes +
  every edge between them).
* ``visualization_url`` — pre-built ``/graph/subgraph`` link to drop
  into an iframe.
* ``summary`` — optional one-paragraph LLM-written review summary.

This is Phase C of the architect-aligned plan. The endpoint pairs
nicely with a GitHub bot or CI hook: POST the PR's unified diff,
get back a graph-evidenced risk view.
"""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request

from app.models.requests import PrImpactRequest
from app.models.responses import PrImpactResponse, Subgraph
from app.services import pr_impact

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["pr-impact"])


@router.post("/pr-impact", response_model=PrImpactResponse)
async def analyze_pr(
    req: PrImpactRequest, request: Request
) -> PrImpactResponse:
    """Resolve the diff, run BFS, return PR-shaped impact response.

    Status mapping:
      * 400 — neither unified_diff nor (refs + path/url) supplied.
      * 404 — dataset not found / not readable.
      * 502 — anything that escapes the SDK or git call.
    """
    if not (
        req.unified_diff
        or req.local_path
        or req.github_url
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "PrImpactRequest needs ONE of: unified_diff, "
                "(local_path + base_ref + head_ref), or "
                "(github_url + base_ref + head_ref)."
            ),
        )

    logger.info(
        "[PR-IMPACT] dataset=%s mode=%s base=%s head=%s depth=%d "
        "max_nodes=%d include_tests=%s",
        req.dataset_name,
        "unified_diff" if req.unified_diff else (
            "local_git" if req.local_path else "github_clone"
        ),
        req.base_ref,
        req.head_ref,
        req.depth,
        req.max_nodes,
        req.include_tests,
    )

    try:
        artifacts = await pr_impact.analyze_pr_impact(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "[PR-IMPACT] failed for dataset=%s", req.dataset_name
        )
        raise HTTPException(
            status_code=502,
            detail=f"pr-impact analysis failed: {exc}",
        ) from exc

    viz_url = _build_viz_url(
        request, req.dataset_name, artifacts.subgraph
    )

    return PrImpactResponse(
        dataset_name=req.dataset_name,
        diff_source=artifacts.diff_source,
        base_ref=artifacts.base_ref,
        head_ref=artifacts.head_ref,
        changed_files=artifacts.changed_files,
        seeds=artifacts.seeds,
        impacted_files=artifacts.impacted_files,
        subgraph=artifacts.subgraph,
        visualization_url=viz_url,
        summary=artifacts.summary,
    )


def _build_viz_url(
    request: Request, dataset_name: str, subgraph: Subgraph
) -> str:
    """``/graph/subgraph`` URL with the PR impact node IDs encoded."""
    base = str(request.base_url).rstrip("/")
    qs = urlencode(
        {
            "dataset_name": dataset_name,
            "node_ids": ",".join(n.id for n in subgraph.nodes),
            "title": "PR impact subgraph",
        }
    )
    return f"{base}/api/v1/code/graph/subgraph?{qs}"
