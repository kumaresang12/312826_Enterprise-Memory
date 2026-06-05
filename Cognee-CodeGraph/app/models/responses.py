"""Response bodies for Cognee-CodeGraph."""

from __future__ import annotations

from typing import Any, List

from pydantic import BaseModel, Field


# ── /ingest + /jobs ────────────────────────────────────────────────


class IngestJobAccepted(BaseModel):
    """First response from POST /ingest — the job is now running."""

    job_id: str
    dataset_name: str
    status_url: str = Field(
        ...,
        description=(
            "Convenience: pre-formatted URL the caller can poll. "
            "Equivalent to ``GET /api/v1/code/jobs/{job_id}``."
        ),
    )


class JobStatus(BaseModel):
    """Snapshot of an ingest job. Returned by /jobs/{id}."""

    job_id: str
    dataset_name: str
    status: str
    message: str = ""
    files_seen: int = 0
    files_parsed: int = 0
    functions: int = 0
    classes: int = 0
    tests: int = 0
    routes: int = 0
    config_keys: int = 0
    edges: dict[str, int] = Field(default_factory=dict)
    cognify: dict[str, str] = Field(default_factory=dict)
    languages: List[str] = Field(default_factory=list)
    started_at: float | None = None
    finished_at: float | None = None
    error: str | None = None
    skipped: List[str] = Field(default_factory=list)


# ── /datasets/{name}/symbols ───────────────────────────────────────


class SymbolDTO(BaseModel):
    """One function / class symbol, returned by the autocomplete API."""

    node_id: str
    type: str  # "FunctionDefinition" | "ClassDefinition"
    name: str
    file_path: str
    language: str | None = None


# ── /datasets/{name}/edges ─────────────────────────────────────────


class EdgeEndpointDTO(BaseModel):
    """Compact view of one side of an edge.

    Just enough metadata to render a "X calls Y" line in the UI
    without a second round-trip to fetch node details.
    """

    node_id: str
    type: str
    name: str
    file_path: str | None = None


class EdgeDTO(BaseModel):
    """A single edge with both endpoints inlined.

    Used by the diagnostic ``/datasets/{name}/edges`` route so an
    operator can answer "show me every calls edge" without poking the
    cognee SDK directly. Properties are passed through verbatim — most
    of the time they're empty, but custom edges (e.g. ``calls`` with
    ``ambiguous=true`` on name-conflict resolution) populate them.
    """

    type: str
    source: EdgeEndpointDTO
    target: EdgeEndpointDTO
    properties: dict[str, Any] = Field(default_factory=dict)


# ── Subgraph shape (shared by /impact and /fix-plan) ───────────────


class SubgraphNode(BaseModel):
    """One node in an impact subgraph."""

    id: str
    type: str
    name: str
    file_path: str | None = None
    language: str | None = None
    role: str = "impacted"  # "seed" | "impacted"
    distance: int = 0
    source_preview: str | None = None


class SubgraphEdge(BaseModel):
    """One edge in an impact subgraph."""

    source: str
    target: str
    type: str  # calls | imports | inherits | references | defines | part_of
    ambiguous: bool = False


class Subgraph(BaseModel):
    """The traversed subgraph used as evidence for /impact and /fix-plan."""

    nodes: List[SubgraphNode] = Field(default_factory=list)
    edges: List[SubgraphEdge] = Field(default_factory=list)


class ImpactedFile(BaseModel):
    """A file touched by the impact traversal + how strongly it was hit."""

    file_path: str
    language: str | None = None
    hit_count: int = 1
    min_distance: int = 1


class ImpactResponse(BaseModel):
    """Body of POST /api/v1/code/impact."""

    dataset_name: str
    seeds: List[SubgraphNode] = Field(default_factory=list)
    impacted_files: List[ImpactedFile] = Field(default_factory=list)
    subgraph: Subgraph
    visualization_url: str = Field(
        ...,
        description=(
            "Pre-built URL pointing at /graph/subgraph with the right "
            "node_ids attached. Drop into an <iframe> to render the "
            "evidence panel."
        ),
    )


# ── Fix plan ───────────────────────────────────────────────────────


class FixStep(BaseModel):
    """A single action in a fix plan."""

    file: str
    symbol: str | None = None
    edit_description: str
    rationale: str
    impact_edge_path: List[str] = Field(
        default_factory=list,
        description=(
            "Chain of node IDs from the seed to this step's file. "
            "Renders directly to the subgraph view as the trail of "
            "evidence the planner used."
        ),
    )


class FixPlan(BaseModel):
    """Structured fix plan body returned by /fix-plan."""

    summary: str
    steps: List[FixStep] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    test_strategy: str = ""


class FixPlanResponse(BaseModel):
    """Body of POST /api/v1/code/fix-plan."""

    dataset_name: str
    intent: str
    seeds: List[SubgraphNode] = Field(default_factory=list)
    plan: FixPlan
    subgraph: Subgraph
    visualization_url: str


# ── PR / diff impact ──────────────────────────────────────────────


class ChangedSymbol(BaseModel):
    """A symbol that overlaps with one or more changed hunks."""

    node_id: str
    name: str
    type: str  # FunctionDefinition | ClassDefinition | TestSymbol | ApiRoute
    file_path: str
    start_line: int
    end_line: int
    change_lines: List[int] = Field(
        default_factory=list,
        description=(
            "List of changed line numbers (head-side) that fall "
            "within this symbol's body. Useful for the UI to "
            "highlight exact deltas, and for the LLM to focus its "
            "review on the modified slice."
        ),
    )


class ChangedFile(BaseModel):
    """One file in the PR — every changed hunk + resolved symbols."""

    file_path: str
    language: str | None = None
    change_type: str = "modified"  # added | modified | deleted | renamed
    changed_line_count: int = 0
    changed_symbols: List[ChangedSymbol] = Field(default_factory=list)


class PrImpactResponse(BaseModel):
    """Body of POST /api/v1/code/pr-impact."""

    dataset_name: str
    diff_source: str  # "unified_diff" | "local_git" | "cloned"
    base_ref: str | None = None
    head_ref: str | None = None
    changed_files: List[ChangedFile] = Field(default_factory=list)
    seeds: List[SubgraphNode] = Field(default_factory=list)
    impacted_files: List[ImpactedFile] = Field(default_factory=list)
    subgraph: Subgraph
    visualization_url: str
    summary: str = Field(
        default="",
        description=(
            "One-paragraph human summary of what changed and what's "
            "at risk. Populated when an LLM is available; empty "
            "string if the LLM call failed or was skipped."
        ),
    )


# ── Datasets list (reused from Cognee-Migration shape) ─────────────


class DatasetDTO(BaseModel):
    """Single dataset entry for the /datasets listing."""

    id: str
    name: str
    owner_id: str | None = None
