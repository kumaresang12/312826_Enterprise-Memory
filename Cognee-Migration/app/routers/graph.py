"""Graph endpoints for the migration sidecar.

Two surface areas:

* ``GET /api/v1/graph/data`` — raw ``{nodes, edges}`` JSON. Stays
  around for tooling / scripted access; the test page no longer
  uses it.
* ``GET /api/v1/graph/html`` — full interactive HTML graph produced
  by cognee's own ``visualize_graph`` task, **rendered in-process**.

Why the in-process renderer instead of round-tripping through
Cognee-Service → upstream cognee ``/api/v1/visualize``?

Cognee's graph store (Ladybug) is a single-writer, single-reader
embedded engine: each ``.lbug`` file can only be held open by one
OS process at a time. Cognee-Migration imports the cognee SDK
directly, so as soon as a migration finishes it's left holding a
live Ladybug connection to that dataset's ``.lbug``. If the user
then asks the upstream ``cognee --serve`` (port 8091) to render
the graph for the SAME dataset, upstream tries to spawn its own
Ladybug subprocess against that ``.lbug``, blocks on the file
lock, hits cognee's 60s init timeout and dies — surfacing as the
``409 Subprocess init timed out`` error you'd otherwise see.

The fix is to keep visualisation in the process that already owns
the connection. That's exactly what this router does: same SDK
call (`visualize_graph()`), same HTML output, but no cross-process
file-lock dance.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.dependencies import MIGRATION_LOCK, get_service_account_user
from app.models.responses import GraphDataResponse
from app.services.graph_introspect import get_graph_data_for_dataset

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["graph"])


@router.get("/graph/data", response_model=GraphDataResponse)
async def graph_data(
    dataset_name: str = Query(
        ...,
        description=(
            "Human-readable dataset name as stored in cognee. The "
            "service-account user must have read permission on it "
            "(automatic for datasets created by /api/v1/migrate)."
        ),
    ),
) -> GraphDataResponse:
    """Return ``{nodes, edges}`` for the named dataset.

    Useful for ad-hoc tooling. The bundled ``test-graph.html`` no
    longer calls this — it embeds the HTML graph below directly.

    Status mapping:
      * 404 — dataset not found / not readable by service account.
      * 502 — any other SDK failure.
    """
    try:
        return await get_graph_data_for_dataset(dataset_name)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[GRAPH/data] failed for dataset=%s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"cognee.get_graph_data failed: {exc}",
        ) from exc


@router.get("/graph/html", response_class=HTMLResponse)
async def graph_html(
    dataset_name: str = Query(
        ...,
        description=(
            "Human-readable dataset name as stored in cognee. Must "
            "be readable by the service-account user."
        ),
    ),
) -> HTMLResponse:
    """Return cognee's interactive HTML graph, rendered in-process.

    Same code path as upstream cognee's ``/api/v1/visualize``, just
    invoked directly via the SDK so the Ladybug connection this
    process already owns is reused. Avoids the cross-process
    ``Subprocess init timed out`` error that bites if you ask
    ``cognee --serve`` (port 8091) to visualize a dataset that
    Cognee-Migration has open.

    Status mapping:
      * 404 — dataset name unknown / not readable.
      * 502 — cognee's ``visualize_graph`` failed for any reason.
    """
    logger.info("[GRAPH/html] dataset=%s", dataset_name)

    # Lazy SDK imports — keeps the FastAPI process startable even
    # if cognee is half-broken; the failure surfaces here on first
    # call instead of at boot.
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
                "Could not import the cognee SDK — Cognee-Migration is "
                "running in a venv that doesn't have it installed. "
                f"Underlying error: {exc}"
            ),
        ) from exc

    user = await get_service_account_user()

    try:
        # We grab MIGRATION_LOCK only across the SDK section. The
        # actual HTML render is cheap; the lock just prevents a
        # concurrent migrate from mutating global cognee context
        # vars halfway through our get-and-render.
        async with MIGRATION_LOCK:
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
                f"dataset={dataset_name!r}. The graph store may be "
                f"empty — has the migration completed?"
            ),
        )

    return HTMLResponse(content=html, media_type="text/html; charset=utf-8")
