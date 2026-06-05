"""Graph visualization endpoints.

Two surface areas:

* ``GET /api/v1/code/graph/html`` — full repo graph using cognee's
  native ``visualize_graph()``, rendered IN-PROCESS so the
  cross-process Ladybug file-lock collision we hit in
  Cognee-Migration doesn't bite us here either.

* ``GET /api/v1/code/graph/subgraph`` — focused subgraph using
  vis-network. Takes a comma-separated ``node_ids`` query param plus
  an optional ``highlight`` path (comma-separated node IDs of the
  edge chain the fix planner used as evidence). Rendered from the
  in-memory graph view, so a freshly ingested dataset can be
  inspected without an extra round-trip.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.dependencies import CODEGRAPH_LOCK, get_service_account_user
from app.services import impact_analyzer
from app.services.subgraph_renderer import render_subgraph_html
from app.models.responses import Subgraph

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["graph"])


# ── Full repo graph (cognee native HTML) ──────────────────────────


@router.get("/graph/html", response_class=HTMLResponse)
async def graph_html(
    dataset_name: str = Query(
        ...,
        description=(
            "Cognee dataset name to render. Must be readable by the "
            "service-account user."
        ),
    ),
) -> HTMLResponse:
    """In-process render of cognee's native graph visualization."""
    logger.info("[GRAPH/html] dataset=%s", dataset_name)

    try:
        from cognee.api.v1.visualize import visualize_graph
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.modules.data.methods import get_authorized_dataset_by_name
    except ImportError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "cognee SDK is not importable — is the cognee venv "
                f"active? Underlying error: {exc}"
            ),
        ) from exc

    user = await get_service_account_user()

    try:
        async with CODEGRAPH_LOCK:
            dataset = await get_authorized_dataset_by_name(
                dataset_name, user, "read"
            )
            if dataset is None:
                raise LookupError(
                    f"Dataset {dataset_name!r} not found or not "
                    f"readable by the service account."
                )
            async with set_database_global_context_variables(
                dataset.id, user.id
            ):
                html = await visualize_graph()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[GRAPH/html] failed for dataset=%s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"cognee.visualize_graph failed: {exc}",
        ) from exc

    if not html or not html.strip():
        raise HTTPException(
            status_code=502,
            detail=(
                f"cognee.visualize_graph returned an empty page for "
                f"dataset={dataset_name!r}. Has the ingest completed?"
            ),
        )
    return HTMLResponse(content=html, media_type="text/html; charset=utf-8")


# ── Full graph as JSON (for external visualization tools) ─────────


@router.get("/graph/json")
async def graph_json(
    dataset_name: str = Query(
        ..., description="Cognee dataset name."
    ),
    max_nodes: int = Query(
        200, ge=1, le=2000, description="Cap on returned nodes."
    ),
) -> dict:
    """Return the full dataset graph as JSON (nodes + edges).

    Designed for consumption by standalone visualization apps
    (e.g. D3 force-directed layouts) that need raw graph data.
    """
    logger.info("[GRAPH/json] dataset=%s max_nodes=%d", dataset_name, max_nodes)

    try:
        view = await impact_analyzer._load_graph_view(dataset_name)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[GRAPH/json] load failed for %s", dataset_name)
        raise HTTPException(
            status_code=502, detail=f"could not load graph: {exc}"
        ) from exc

    # Build node list (capped)
    node_ids = list(view.nodes.keys())[:max_nodes]
    node_set = set(node_ids)

    nodes = []
    for nid in node_ids:
        props = view.nodes[nid]
        nodes.append({
            "id": nid,
            "label": props.get("name") or nid.split("/")[-1].split("::")[-1],
            "type": props.get("type", "Unknown"),
            "file_path": props.get("file_path", ""),
            "description": props.get("description", ""),
            "role": "default",
        })

    # Build edge list (only between included nodes)
    edges = []
    for src, tgt, etype, _props in view.edges:
        if src in node_set and tgt in node_set:
            edges.append({
                "source": src,
                "target": tgt,
                "type": etype,
            })

    return {
        "subgraph": {
            "nodes": nodes,
            "edges": edges,
        },
        "total_nodes_in_dataset": len(view.nodes),
        "total_edges_in_dataset": len(view.edges),
    }


# ── Focused subgraph (vis-network HTML) ───────────────────────────


@router.get("/graph/subgraph", response_class=HTMLResponse)
async def graph_subgraph(
    dataset_name: str = Query(
        ...,
        description="Dataset to read the node properties from.",
    ),
    node_ids: str = Query(
        "",
        description=(
            "Comma-separated list of node IDs to include. The matching "
            "edges (only those whose both endpoints are in the set) "
            "are drawn alongside."
        ),
    ),
    highlight: str = Query(
        "",
        description=(
            "Optional comma-separated chain of node IDs to emphasise "
            "(thicker borders/edges). Used by the fix-plan UI to show "
            "the path of evidence for a single step."
        ),
    ),
    title: str = Query(
        "Impact subgraph", description="Page title."
    ),
) -> HTMLResponse:
    """Render a small focused subgraph as a standalone HTML page."""
    ids = [s.strip() for s in node_ids.split(",") if s.strip()]
    highlight_ids = [s.strip() for s in highlight.split(",") if s.strip()]
    if not ids:
        # Render the empty-state page so the iframe shows something
        # useful even before the user has run a query.
        return HTMLResponse(
            content=render_subgraph_html(
                title="No nodes selected",
                subgraph=Subgraph(),
            ),
            media_type="text/html; charset=utf-8",
        )

    try:
        view = await impact_analyzer._load_graph_view(dataset_name)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[GRAPH/subgraph] load failed for %s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"could not load graph view: {exc}",
        ) from exc

    selected = set(ids)
    nodes = [
        n for n in (
            view.to_subgraph_node(nid, "impacted", 0) for nid in ids
        ) if n is not None
    ]
    # Re-tag the first node as seed if highlight starts with it — so
    # users sharing a deep-link see the same colouring as the
    # original /impact response.
    if highlight_ids:
        seed = highlight_ids[-1]
        for n in nodes:
            if n.id == seed:
                n.role = "seed"
                break

    edges = []
    for src, tgt, etype, props in view.edges:
        if src in selected and tgt in selected:
            from app.models.responses import SubgraphEdge

            edges.append(
                SubgraphEdge(
                    source=src,
                    target=tgt,
                    type=etype,
                    ambiguous=bool(props.get("ambiguous")),
                )
            )

    return HTMLResponse(
        content=render_subgraph_html(
            title=title,
            subgraph=Subgraph(nodes=nodes, edges=edges),
            highlight_path=highlight_ids,
        ),
        media_type="text/html; charset=utf-8",
    )
