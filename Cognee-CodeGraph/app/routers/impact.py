"""POST /api/v1/code/impact — return blast-radius for a target.

Body: ``ImpactRequest`` (dataset_name + target + depth + max_nodes).
Response: ``ImpactResponse`` (seeds + impacted_files + subgraph +
visualization_url).

The ``visualization_url`` field is a pre-built URL pointing at the
local ``/graph/subgraph`` endpoint with the right node IDs attached.
Dropping it into an iframe in test-code.html is enough to render the
evidence panel.
"""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request

from app.models.requests import ImpactRequest
from app.models.responses import ImpactResponse, Subgraph
from app.services import impact_analyzer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["impact"])


@router.post("/impact", response_model=ImpactResponse)
async def impact(req: ImpactRequest, request: Request) -> ImpactResponse:
    """Run BFS reverse-traversal and return seeds + subgraph.

    Status mapping:
      * 400 — empty target (neither file/symbol nor description).
      * 404 — dataset not found / not readable.
      * 502 — anything that escapes the SDK call (auth, graph fetch).
    """
    if not (
        req.target.description
        or req.target.file
        or req.target.symbol
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "ImpactRequest.target must set at least one of "
                "`file`, `symbol`, or `description`."
            ),
        )

    logger.info(
        "[IMPACT] dataset=%s target=%s depth=%d max_nodes=%d",
        req.dataset_name,
        req.target,
        req.depth,
        req.max_nodes,
    )

    try:
        result = await impact_analyzer.analyze_impact(
            dataset_name=req.dataset_name,
            target=req.target,
            depth=req.depth,
            max_nodes=req.max_nodes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[IMPACT] failed for dataset=%s", req.dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"impact analysis failed: {exc}",
        ) from exc

    subgraph = Subgraph(nodes=result.nodes, edges=result.edges)
    visualization_url = _build_viz_url(request, req.dataset_name, subgraph)

    return ImpactResponse(
        dataset_name=req.dataset_name,
        seeds=result.seeds,
        impacted_files=result.impacted_files,
        subgraph=subgraph,
        visualization_url=visualization_url,
    )


def _build_viz_url(
    request: Request, dataset_name: str, subgraph: Subgraph
) -> str:
    """Compose a ``/graph/subgraph`` URL with dataset + node IDs encoded."""
    base = str(request.base_url).rstrip("/")
    qs = urlencode(
        {
            "dataset_name": dataset_name,
            "node_ids": ",".join(n.id for n in subgraph.nodes),
            "title": "Impact subgraph",
        }
    )
    return f"{base}/api/v1/code/graph/subgraph?{qs}"
