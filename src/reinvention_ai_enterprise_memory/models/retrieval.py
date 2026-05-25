"""
Retrieval request and response models
"""

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_serializer

from src.reinvention_ai_enterprise_memory.models.arc_retrieval import (
    ArcEntity,
    PipelineMetadata,
)


class FilterCriteria(BaseModel):
    """Filter criteria for retrieval"""

    similarity_percentage: float = Field(
        default=15.0,
        ge=0.0,
        le=100.0,
        description="Minimum similarity percentage threshold (0-100)",
    )
    source_id: str | None = Field(
        default=None, description="Filter by source/use case identifier (optional)"
    )


class RetrievalRequest(BaseModel):
    """Request model for document retrieval"""

    search_query: str = Field(..., description="User's search query")
    next_token: int | None = Field(
        default=1,
        ge=1,
        le=100,
        description=(
            "1-based page number for pagination. "
            "Maximum value is 100 — requests beyond page 100 are rejected to prevent "
            "runaway pagination and excessive memory usage. If your result set requires "
            "more than 100 pages, reduce chunk_limit or narrow the search query."
        ),
    )
    ingestion_id: str | list[str] | None = Field(
        default=None,
        description=(
            "Optional ingestion ID(s) to filter retrieval. "
            "Accepts either a single string or a list of strings. "
            "When multiple IDs are provided, retrieves documents from ANY of the specified ingestions."
        ),
    )
    document_id: str | None = Field(
        default=None,
        description="Optional document_id to filter by a specific file within an upload",
    )

    chunk_limit: int = Field(default=10, ge=1, le=100, description="Number of chunks per page")
    source_id: str | None = Field(
        default=None,
        description=(
            "Optional source identifier (project_id value). "
            "When provided, retrieval is scoped to the project's dedicated Milvus collection. "
            "BREAKING CHANGE (v0.2.0): source_id was previously a field inside filter_criteria. "
            "It has been promoted to a top-level request parameter because it controls collection "
            "routing (a pre-search decision), not post-search filtering. "
            "Callers must move source_id out of filter_criteria and pass it at the top level."
        ),
    )
    filter_criteria: FilterCriteria | None = Field(
        default_factory=FilterCriteria, description="Filter criteria for similarity search"
    )
    method_one_retrieval: bool = Field(
        default=False,
        description=(
            "Enable Method One two-phase SA retrieval. "
            "When true, performs LLM-based selection from top vector search candidates "
            "to identify the best-matching Standard Approach, then filters the plan "
            "to query-relevant phases and method groups. "
            "The selected SA slug and filtered plan are returned in the response."
        ),
    )

    # ARC enriched retrieval fields
    arc_retrieval: bool = Field(
        default=False,
        description=(
            "Enable ARC enriched retrieval pipeline. "
            "When true, triggers entity-aware retrieval with companion data loading "
            "for Accenture solutions and assets. Mutually exclusive with method_one_retrieval."
        ),
    )
    requested_sections: list[str] | None = Field(
        default=None,
        description=(
            "Companion data sections to load. None = all sections. "
            "Solution sections: kx_documents, experts, experts_deep_link, offerings, "
            "asset_summary, assets, industries, services. "
            "Asset sections: catalog_links, client_stories, benefits, description, "
            "contacts, solutions, metadata."
        ),
    )
    skip_query_optimization: bool = Field(
        default=False,
        description=(
            "Skip LLM query optimization (Step 1). "
            "When true, the raw search_query is used as-is for Milvus retrieval. "
            "Only applicable when arc_retrieval=true."
        ),
    )


class ChunkResult(BaseModel):
    """Individual chunk result"""

    chunk_id: str
    chunk_text: str
    file_name: str
    source_id: str | None = None
    topic_name: str | None = None
    cosine_similarity: float
    similarity_percentage: float
    ingestion_id: str
    embedding: list[float] | None = None  # Optional embedding for deduplication (not serialized in response)

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Omit source_id, topic_name, and embedding from the response when they are None."""
        data = handler(self)
        if data.get("source_id") is None:
            data.pop("source_id", None)
        if data.get("topic_name") is None:
            data.pop("topic_name", None)
        # Always omit embedding from API response (internal use only)
        data.pop("embedding", None)
        return data


class RetrievalResponse(BaseModel):
    """Response model for document retrieval"""

    search_query: str
    total_results: int
    chunks: list[ChunkResult]
    metadata: dict[str, Any] = {}
    llm_response: str | None = Field(
        default=None,
        description="Optional LLM-generated summary or analysis of retrieved documents",
    )
    selected_sa: str | None = Field(
        default=None,
        description=(
            "Selected Standard Approach slug from Method One two-phase retrieval. "
            "Only present when method_one_retrieval=true in the request."
        ),
    )
    sa_plan: list[dict[str, Any]] = Field(
        default_factory=list,
        description=(
            "Ordered list of plan steps for the selected Standard Approach. "
            "Each entry contains phase, stepNumber, stepName, and stepDescription. "
            "Only populated when method_one_retrieval=true and a valid SA is selected."
        ),
    )

    # ARC enriched retrieval fields
    entities: list[ArcEntity] | None = Field(
        default=None,
        description="Selected entities with companion data. Only present when arc_retrieval=true.",
    )
    pipeline_metadata: PipelineMetadata | None = Field(
        default=None,
        description="ARC pipeline execution metadata. Only present when arc_retrieval=true.",
    )
    warnings: list[str] | None = Field(
        default=None,
        description="Soft failure messages from the ARC pipeline. Only present when arc_retrieval=true.",
    )

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Conditionally include method_one and ARC fields based on metadata flags."""
        data = handler(self)
        if self.metadata.get("method_one_retrieval"):
            data["selected_sa"] = self.selected_sa
            data["sa_plan"] = self.sa_plan
        else:
            data.pop("selected_sa", None)
            data.pop("sa_plan", None)

        if self.metadata.get("arc_retrieval"):
            data["entities"] = [e.model_dump() for e in self.entities] if self.entities else []
            data["pipeline_metadata"] = self.pipeline_metadata.model_dump() if self.pipeline_metadata else None
            data["warnings"] = self.warnings if self.warnings else []
        else:
            data.pop("entities", None)
            data.pop("pipeline_metadata", None)
            data.pop("warnings", None)
        return data