"""POST /api/v1/code/fix-plan — graph-evidenced fix plan."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request

from app.models.requests import FixPlanRequest
from app.models.responses import FixPlanResponse, Subgraph
from app.services import fix_planner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["fix-plan"])


@router.post("/fix-plan", response_model=FixPlanResponse)
async def fix_plan(req: FixPlanRequest, request: Request) -> FixPlanResponse:
    """Produce a fix plan + the subgraph that justified each step.

    Flow:
      1. Run impact analysis to get seeds + subgraph (the evidence).
      2. Call the LLM with the seed source + impacted-symbol snippets
         and the user's intent. Cognee's structured-output framework
         returns a ``FixPlan`` directly.
      3. For each ``FixStep``, attach the BFS chain that led from a
         seed to the step's file — so the UI can highlight the path.

    Status mapping:
      * 400 — bad target.
      * 404 — dataset not found.
      * 502 — LLM call or graph fetch failed.
    """
    if not (
        req.target.description
        or req.target.file
        or req.target.symbol
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "FixPlanRequest.target must set at least one of "
                "`file`, `symbol`, or `description`."
            ),
        )

    logger.info(
        "[FIX-PLAN] dataset=%s target=%s intent=%r depth=%d max_nodes=%d",
        req.dataset_name,
        req.target,
        req.intent[:80],
        req.depth,
        req.max_nodes,
    )

    try:
        plan, impact = await fix_planner.build_fix_plan(req)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[FIX-PLAN] failed for dataset=%s", req.dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"fix-plan generation failed: {exc}",
        ) from exc

    subgraph = Subgraph(nodes=impact.nodes, edges=impact.edges)
    visualization_url = _build_viz_url(request, req.dataset_name, subgraph)

    return FixPlanResponse(
        dataset_name=req.dataset_name,
        intent=req.intent,
        seeds=impact.seeds,
        plan=plan,
        subgraph=subgraph,
        visualization_url=visualization_url,
    )


def _build_viz_url(
    request: Request, dataset_name: str, subgraph: Subgraph
) -> str:
    base = str(request.base_url).rstrip("/")
    qs = urlencode(
        {
            "dataset_name": dataset_name,
            "node_ids": ",".join(n.id for n in subgraph.nodes),
            "title": "Fix-plan evidence",
        }
    )
    return f"{base}/api/v1/code/graph/subgraph?{qs}"
