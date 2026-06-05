"""GET /api/v1/code/datasets/{name}/symbols — autocomplete source.
GET /api/v1/code/datasets/{name}/edges    — diagnostic edge dump.

The UI uses ``/symbols`` to power the file + symbol picker on the
Impact / Fix-Plan tabs without making the user type exact UUIDs.

``/edges`` is the matching read-only debug view: filter by edge
type (``calls``, ``imports``, ``inherits``, ``defines``, ``serves``,
``tests``, ``reads_config``) and the endpoint inlines both endpoints'
names + file paths so an operator can sanity-check the parser's call
resolution without touching the cognee SDK.

Both routes reuse the same in-memory ``_GraphView`` the impact
analyzer builds — so they're cheap once a dataset is hot and don't
mutate any cognee state.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from app.models.responses import EdgeDTO, EdgeEndpointDTO, SymbolDTO
from app.services import impact_analyzer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/code", tags=["symbols"])


_SYMBOL_TYPES = {"FunctionDefinition", "ClassDefinition"}


@router.get(
    "/datasets/{dataset_name}/symbols",
    response_model=list[SymbolDTO],
)
async def list_symbols(
    dataset_name: str,
    query: str | None = Query(
        default=None,
        description=(
            "Optional case-insensitive substring match against the "
            "symbol name OR file path. Empty returns the first "
            "`limit` symbols (sorted alphabetically)."
        ),
    ),
    limit: int = Query(
        default=50, ge=1, le=500, description="Cap on results."
    ),
) -> list[SymbolDTO]:
    """List functions + classes defined in a dataset."""
    try:
        view = await impact_analyzer._load_graph_view(dataset_name)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[SYMBOLS] failed for dataset=%s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"could not load graph view: {exc}",
        ) from exc

    needle = query.lower() if query else None

    rows: list[SymbolDTO] = []
    for node_id, props in view.nodes.items():
        ntype = props.get("type") or props.get("node_type")
        if ntype not in _SYMBOL_TYPES:
            continue
        name = props.get("name") or ""
        file_path = props.get("file_path") or ""
        if needle:
            if needle not in str(name).lower() and needle not in str(
                file_path
            ).lower():
                continue
        rows.append(
            SymbolDTO(
                node_id=node_id,
                type=str(ntype),
                name=str(name),
                file_path=str(file_path),
                language=props.get("language"),
            )
        )

    rows.sort(key=lambda r: (r.file_path, r.name))
    return rows[:limit]


# Edge types we know how to render. Anything else still works (it's
# not a hard allow-list) — the constant just doubles as the OpenAPI
# enum so the UI / curl examples are nudged toward the supported set.
_KNOWN_EDGE_TYPES = (
    "calls",
    "imports",
    "inherits",
    "defines",
    "part_of",
    "serves",
    "tests",
    "reads_config",
)


@router.get(
    "/datasets/{dataset_name}/edges",
    response_model=list[EdgeDTO],
    summary="List edges of a given type with both endpoints inlined.",
)
async def list_edges(
    dataset_name: str,
    type: str = Query(
        default="calls",
        description=(
            "Edge type to dump. Common values: " + ", ".join(_KNOWN_EDGE_TYPES) +
            ". Other types in the graph are still returned if requested."
        ),
    ),
    limit: int = Query(
        default=200, ge=1, le=2000, description="Cap on results."
    ),
) -> list[EdgeDTO]:
    """Dump every edge of the requested type in this dataset.

    Useful when you want to answer "did the parser actually link
    function A to function B?" without writing graph queries by hand.
    Returns endpoint names + file paths inline so the response is
    self-contained.
    """
    try:
        view = await impact_analyzer._load_graph_view(dataset_name)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("[EDGES] failed for dataset=%s", dataset_name)
        raise HTTPException(
            status_code=502,
            detail=f"could not load graph view: {exc}",
        ) from exc

    needle = type.strip().lower()
    out: list[EdgeDTO] = []
    for source_id, target_id, edge_type, props in view.edges:
        if str(edge_type).lower() != needle:
            continue
        source_props = view.nodes.get(source_id) or {}
        target_props = view.nodes.get(target_id) or {}
        out.append(
            EdgeDTO(
                type=str(edge_type),
                source=EdgeEndpointDTO(
                    node_id=source_id,
                    type=str(
                        source_props.get("type")
                        or source_props.get("node_type")
                        or "Unknown"
                    ),
                    name=str(
                        source_props.get("name")
                        or source_props.get("file_path")
                        or source_id
                    ),
                    file_path=(
                        str(source_props.get("file_path"))
                        if source_props.get("file_path")
                        else None
                    ),
                ),
                target=EdgeEndpointDTO(
                    node_id=target_id,
                    type=str(
                        target_props.get("type")
                        or target_props.get("node_type")
                        or "Unknown"
                    ),
                    name=str(
                        target_props.get("name")
                        or target_props.get("file_path")
                        or target_id
                    ),
                    file_path=(
                        str(target_props.get("file_path"))
                        if target_props.get("file_path")
                        else None
                    ),
                ),
                properties=dict(props or {}),
            )
        )
        if len(out) >= limit:
            break

    out.sort(
        key=lambda e: (
            e.source.file_path or "",
            e.source.name,
            e.target.name,
        )
    )
    return out
