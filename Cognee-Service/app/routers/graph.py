"""Graph visualisation endpoint.

Surfaces Cognee's interactive knowledge-graph visualisation through
the proxy so callers (test-chat, canvas, ops scripts) can render the
graph for a dataset in an iframe without having to know:

* the dataset's UUID (we resolve name → UUID upstream),
* the upstream service JWT (the proxy holds it),
* the upstream's quirky 409-on-everything error contract.

The response is an HTML page produced by Cognee's
``cognee_network_visualization`` (d3-based). It is fully
self-contained — no external assets, no CORS dependencies — so it
drops cleanly into an ``<iframe srcdoc>`` or ``<iframe src>``.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.dependencies import get_cognee_client
from app.services.cognee_client import CogneeClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["graph"])


@router.get("/graph", response_class=HTMLResponse)
async def get_graph(
    dataset_name: str = Query(
        ...,
        description=(
            "Human-readable dataset name as known to Cognee. Resolved "
            "to the upstream UUID inside the proxy."
        ),
    ),
    client: CogneeClient = Depends(get_cognee_client),
) -> HTMLResponse:
    """Return Cognee's interactive HTML graph for ``dataset_name``.

    Response body is a complete HTML document (with inline CSS + JS)
    that renders an interactive force-directed graph of the dataset's
    nodes and edges. Embed it directly in an iframe — no XHR fetch
    needed by the consumer.
    """
    logger.info("[GRAPH] dataset=%s", dataset_name)

    try:
        body, content_type = await client.get_graph_html(dataset_name)
    except LookupError as exc:
        # Dataset name doesn't exist upstream. 404 is the honest
        # status here — clearer than the 502 we'd otherwise emit
        # for "proxy → upstream transport failure".
        logger.warning("[GRAPH] %s", exc)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        # Any other failure — auth, transport, upstream render error,
        # 409 envelope — surfaces as a clean 502 with the underlying
        # reason so operators can see WHY the iframe is blank without
        # diffing two server logs.
        logger.exception("[GRAPH] failed for dataset=%s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"cognee.visualize failed: {exc}",
        ) from exc

    # We deliberately pass the full HTML through with the upstream's
    # content-type (defaulted to text/html in the client). No re-
    # rendering, no proxying of subresource requests — Cognee builds a
    # single self-contained page on purpose.
    return HTMLResponse(content=body, media_type=content_type)
