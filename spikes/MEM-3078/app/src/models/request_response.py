from typing import Literal

from pydantic import BaseModel, Field


CacheMode = Literal["none", "full", "rag", "journey"]


class ContextFrameRequest(BaseModel):
    tenant_id: str = Field(default="tenant-a")
    project_id: str = Field(default="project-1")
    user_query: str = Field(
        default=(
            "Generate a planning context frame for tenant-a and project-1, including milestones, "
            "dependency risks, and recommended next actions.\n"
            "Use journey history and retrieved knowledge to prioritize work that improves p95 latency "
            "while preserving response quality."
        )
    )
    cache_mode: CacheMode = Field(default="none")
    parallel: bool = Field(default=False)


class StageLatency(BaseModel):
    project_context_ms: float
    rag_ms: float
    neo4j_ms: float
    merge_ms: float
    total_ms: float
    cache_hit_ms: float | None = None
    cache_hit: bool = False


class ContextFrameResponse(BaseModel):
    scenario: str
    data: dict
    latency: StageLatency


class LoadTestRequest(BaseModel):
    scenario: str = Field(default="cold")
    cache_mode: CacheMode = Field(default="none")
    parallel: bool = Field(default=False)
    requests: int = Field(default=50, ge=1, le=5000)
    concurrency: int = Field(default=10, ge=1, le=500)


class Percentiles(BaseModel):
    p50: float
    p95: float
    p99: float


class StagePercentiles(BaseModel):
    project_context_ms: Percentiles
    rag_ms: Percentiles
    neo4j_ms: Percentiles
    merge_ms: Percentiles
    total_ms: Percentiles
    cache_hit_ms: Percentiles | None


class ScenarioReport(BaseModel):
    scenario: str
    sample_size: int
    cache_hit_ratio: float
    stage_percentiles: StagePercentiles
