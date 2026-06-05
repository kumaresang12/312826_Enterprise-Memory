"""Read-side helpers: list datasets + project graph data as JSON.

These exist because cognee's HTTP surface only exposes the graph as
a fully-rendered HTML page (``/api/v1/visualize``), but the test
page needs raw ``{nodes, edges}`` JSON so the user can filter to a
single table client-side. The cleanest path is to read the graph
directly via the SDK — which only this module is allowed to do.

The :func:`list_datasets_for_service_account` and
:func:`get_graph_data_for_dataset` helpers stay deliberately narrow:
they touch the SDK, project to a JSON-safe shape, and get out. All
filtering / rendering happens in the browser.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from app.dependencies import MIGRATION_LOCK, get_service_account_user
from app.models.responses import (
    DatasetDTO,
    GraphDataResponse,
    GraphEdge,
    GraphNode,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Datasets list
# ---------------------------------------------------------------------------


async def list_datasets_for_service_account() -> list[DatasetDTO]:
    """Return every dataset readable by the service account.

    Scope == service-account user. Matches what Cognee-Service sees
    via its JWT — anything Cognee-Migration created shows up here
    too because both run as the same identity.
    """
    user = await get_service_account_user()

    try:
        from cognee.modules.data.methods import get_authorized_existing_datasets
    except ImportError as exc:
        raise RuntimeError(
            "Could not import the cognee SDK — Cognee-Migration is "
            "running in a venv that doesn't have it installed. Activate "
            "the cognee venv (typically "
            "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1) "
            "and restart `python -m app.main`. Underlying error: "
            f"{exc}"
        ) from exc

    datasets = await get_authorized_existing_datasets(None, "read", user)
    return [
        DatasetDTO(
            id=str(ds.id),
            name=str(ds.name),
            owner_id=str(ds.owner_id) if getattr(ds, "owner_id", None) else None,
        )
        for ds in datasets
    ]


# ---------------------------------------------------------------------------
# Graph data
# ---------------------------------------------------------------------------


async def get_graph_data_for_dataset(dataset_name: str) -> GraphDataResponse:
    """Return ``{nodes, edges}`` for a dataset in a JSON-safe shape.

    Flow:
      1. Resolve the named dataset (404-ish if absent — we raise
         :class:`LookupError` and let the router map it).
      2. Enter the dataset's database context.
      3. Call ``graph_engine.get_graph_data()`` — returns adapter-
         specific node/edge tuples.
      4. Project to flat :class:`GraphNode` / :class:`GraphEdge`
         models so the client doesn't need to know how cognee
         spells "node type" (it differs subtly per adapter).

    The lock is held only across the SDK call sequence; once we
    have the materialised nodes/edges the projection is pure
    Python and doesn't need it.
    """
    user = await get_service_account_user()

    try:
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.infrastructure.databases.graph import get_graph_engine
        from cognee.modules.data.methods import get_authorized_dataset_by_name
    except ImportError as exc:
        raise RuntimeError(
            "Could not import the cognee SDK — Cognee-Migration is "
            "running in a venv that doesn't have it installed. Activate "
            "the cognee venv (typically "
            "C:\\Projects\\Reinv.AI\\cognee\\.venv\\Scripts\\Activate.ps1) "
            "and restart `python -m app.main`. Underlying error: "
            f"{exc}"
        ) from exc

    async with MIGRATION_LOCK:
        dataset = await get_authorized_dataset_by_name(
            dataset_name, user, "read"
        )
        if dataset is None:
            raise LookupError(
                f"Dataset {dataset_name!r} not found or not readable by "
                f"the service account."
            )

        async with set_database_global_context_variables(dataset.id, user.id):
            graph = await get_graph_engine()
            raw_nodes, raw_edges = await graph.get_graph_data()

    nodes = [_project_node(n) for n in raw_nodes]
    nodes = [n for n in nodes if n is not None]
    edges = [_project_edge(e) for e in raw_edges]
    edges = [e for e in edges if e is not None]

    logger.info(
        "[INTROSPECT] dataset=%s nodes=%d edges=%d",
        dataset_name,
        len(nodes),
        len(edges),
    )

    return GraphDataResponse(
        dataset_name=dataset_name,
        nodes=nodes,
        edges=edges,
    )


# ---------------------------------------------------------------------------
# Adapter-shape normalisers
# ---------------------------------------------------------------------------


def _project_node(raw: Any) -> GraphNode | None:
    """Coerce one adapter-shaped node into a :class:`GraphNode`.

    Different cognee graph adapters return slightly different
    shapes. The common contract across postgres / ladybug / kuzu is
    a tuple of ``(node_id, properties_dict)``. Neo4j-style adapters
    return objects with ``id`` / ``labels`` / ``properties``
    attributes. We accept both.
    """
    try:
        if isinstance(raw, tuple) and len(raw) >= 2:
            node_id, props = raw[0], raw[1]
            props = props if isinstance(props, dict) else {}
        elif hasattr(raw, "id"):
            node_id = getattr(raw, "id", None)
            props = (
                getattr(raw, "properties", None)
                or _to_dict_safe(raw)
                or {}
            )
        elif isinstance(raw, dict):
            node_id = raw.get("id") or raw.get("node_id")
            props = raw
        else:
            return None

        if node_id is None:
            return None

        # Type: cognee migration tagged nodes with ``type`` =
        # ``TableType`` / ``TableRow`` / ``ColumnValue`` /
        # ``DatabaseSchema`` / ``SchemaTable`` / ``SchemaRelationship``.
        # Fall back to a string of the class if that ever shifts.
        node_type = (
            props.get("type")
            or props.get("node_type")
            or props.get("__class__")
            or "Unknown"
        )

        # Label preference order for human-friendly node text:
        #   * ``name`` — set by migrate_relational_database for both
        #     TableType (= table name) and TableRow (= "table:pk").
        #   * ``label`` — sometimes present from other ingest paths.
        #   * fall back to the id stringified.
        label = props.get("name") or props.get("label") or str(node_id)

        return GraphNode(
            id=str(node_id),
            label=str(label),
            type=str(node_type),
            properties=_jsonable(props),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[INTROSPECT] Could not project node (%s) %r: %s",
            type(raw).__name__,
            str(raw)[:120],
            exc,
        )
        return None


def _project_edge(raw: Any) -> GraphEdge | None:
    """Coerce one adapter-shaped edge into a :class:`GraphEdge`."""
    try:
        if isinstance(raw, tuple) and len(raw) >= 3:
            source, target, rel = raw[0], raw[1], raw[2]
            props = raw[3] if len(raw) >= 4 and isinstance(raw[3], dict) else {}
        elif isinstance(raw, dict):
            source = raw.get("source") or raw.get("source_node_id")
            target = raw.get("target") or raw.get("target_node_id")
            rel = raw.get("type") or raw.get("relationship_name") or "related_to"
            props = raw
        else:
            return None

        if source is None or target is None:
            return None

        return GraphEdge(
            source=str(source),
            target=str(target),
            type=str(rel or "related_to"),
            properties=_jsonable(props),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[INTROSPECT] Could not project edge (%s) %r: %s",
            type(raw).__name__,
            str(raw)[:120],
            exc,
        )
        return None


def _to_dict_safe(obj: Any) -> dict[str, Any]:
    """Best-effort ``dict()`` of an arbitrary cognee datapoint."""
    if hasattr(obj, "model_dump"):
        try:
            return obj.model_dump()
        except Exception:  # noqa: BLE001
            pass
    if hasattr(obj, "dict"):
        try:
            return obj.dict()
        except Exception:  # noqa: BLE001
            pass
    if hasattr(obj, "__dict__"):
        return {k: v for k, v in obj.__dict__.items() if not k.startswith("_")}
    return {}


def _jsonable(d: dict[str, Any]) -> dict[str, Any]:
    """Strip values that pydantic / json can't natively serialise.

    Cognee stores some props as UUIDs, datetimes, raw bytes, or
    nested objects. We coerce conservatively: UUIDs → str, anything
    that ``json.dumps`` rejects → its ``repr()``. Keeps the wire
    payload simple to debug without losing visibility.
    """
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, UUID):
            out[k] = str(v)
        elif isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v
        elif isinstance(v, (list, tuple)):
            out[k] = [_one_jsonable(x) for x in v]
        elif isinstance(v, dict):
            out[k] = _jsonable(v)
        else:
            out[k] = _one_jsonable(v)
    return out


def _one_jsonable(v: Any) -> Any:
    if isinstance(v, UUID):
        return str(v)
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        return repr(v)
