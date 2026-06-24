"""Pydantic request/response models for code impact and fix-plan."""

from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class ImpactTarget(BaseModel):
    file: str | None = Field(default=None)
    symbol: str | None = Field(default=None)
    description: str | None = Field(default=None)


class ImpactRequest(BaseModel):
    dataset_name: str = Field(..., min_length=1)
    target: ImpactTarget | None = None
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=50, ge=5, le=200)


class FixPlanRequest(BaseModel):
    dataset_name: str = Field(..., min_length=1)
    target: ImpactTarget | None = Field(default=None)
    intent: str = Field(..., min_length=3, max_length=4000)
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=50, ge=5, le=200)


class SubgraphNode(BaseModel):
    id: str
    type: str
    name: str
    file_path: str | None = None
    language: str | None = None
    role: str = "impacted"
    distance: int = 0
    source_preview: str | None = None


class SubgraphEdge(BaseModel):
    source: str
    target: str
    type: str
    ambiguous: bool = False


class Subgraph(BaseModel):
    nodes: List[SubgraphNode] = Field(default_factory=list)
    edges: List[SubgraphEdge] = Field(default_factory=list)


class ImpactedFile(BaseModel):
    file_path: str
    language: str | None = None
    hit_count: int = 1
    min_distance: int = 1


class ImpactResponse(BaseModel):
    dataset_name: str
    seeds: List[SubgraphNode] = Field(default_factory=list)
    impacted_files: List[ImpactedFile] = Field(default_factory=list)
    subgraph: Subgraph


class FixStep(BaseModel):
    file: str
    symbol: str | None = None
    edit_description: str
    rationale: str
    impact_edge_path: List[str] = Field(default_factory=list)


class FixPlan(BaseModel):
    summary: str
    steps: List[FixStep] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    test_strategy: str = ""


class FixPlanResponse(BaseModel):
    dataset_name: str
    intent: str
    seeds: List[SubgraphNode] = Field(default_factory=list)
    plan: FixPlan
    subgraph: Subgraph
