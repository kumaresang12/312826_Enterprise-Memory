"""
ARC retrieval request and response models
"""

from pydantic import BaseModel, Field


class ArcEntity(BaseModel):
    """Enriched entity returned by the ARC pipeline"""

    entity_type: str = Field(description="'solution' or 'asset'")
    slug: str = Field(description="Entity identifier (e.g., 'advanced-ai')")
    confidence: float = Field(description="Max similarity percentage from chunks")
    chunk_count: int = Field(description="Number of chunks matching this entity")
    content_types: list[str] = Field(
        default_factory=list,
        description="Document types that matched (e.g., 'solution-narrative', 'client-stories')",
    )
    companion_data: dict | None = Field(
        default=None,
        description="Filtered companion JSON (None if file not found)",
    )
    companion_summary: str | None = Field(
        default=None,
        description="Pre-rendered text of companion data, ready for LLM injection",
    )


class PipelineMetadata(BaseModel):
    """Metadata about the ARC pipeline execution"""

    query_optimization: str = Field(
        description="'optimized' | 'skipped' | 'error_used_original'"
    )
    optimized_query: str | None = Field(
        default=None,
        description="Rewritten query (None if skipped/failed)",
    )
    sub_query_count: int = Field(
        description="Total sub-queries used for vector retrieval in ARC Step 2",
    )
    entity_selection: str = Field(
        description="'llm' | 'score_based' | 'score_based_fallback'"
    )
    selected_sections: list[str] | None = Field(
        default=None,
        description="Sections loaded (None = all sections)",
    )
    total_candidates: int = Field(
        description="Entities identified before selection",
    )
    companion_budget_chars: int = Field(
        description="Total chars of loaded companion data",
    )
    companion_budget_limit: int = Field(
        description="Configured limit (default 40,000)",
    )
    latency_ms: float = Field(
        description="Total pipeline time in milliseconds",
    )
    step_latencies_ms: dict[str, float] | None = Field(
        default=None,
        description="Per-step latency breakdown in milliseconds",
    )
