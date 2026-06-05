"""Response bodies for Cognee-Migration."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class MigrateResponse(BaseModel):
    """Outcome of a ``/api/v1/migrate`` call."""

    dataset_name: str
    dataset_id: str = Field(
        ...,
        description=(
            "UUID of the cognee dataset that now contains the "
            "migrated graph. Stable across re-runs against the same "
            "name."
        ),
    )
    nodes_count: int
    edges_count: int
    tables: list[str] = Field(
        default_factory=list,
        description=(
            "Names of tables that were ingested. Useful for the "
            "test page's per-table filter dropdown so it doesn't "
            "need a second round-trip after migrate."
        ),
    )


class DatasetDTO(BaseModel):
    """Single dataset entry for the ``/api/v1/datasets`` listing."""

    id: str
    name: str
    owner_id: str | None = None


class GraphNode(BaseModel):
    """One node in a dataset's knowledge graph.

    Shape is deliberately permissive: we project cognee's internal
    datapoint into id/label/type + a flat properties bag so the
    client renderer can group by ``type`` (TableType, TableRow,
    ColumnValue, …) without knowing cognee's class hierarchy.
    """

    id: str
    label: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """One edge in a dataset's knowledge graph."""

    source: str
    target: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphDataResponse(BaseModel):
    """Full nodes + edges payload for a dataset, JSON-safe."""

    dataset_name: str
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
