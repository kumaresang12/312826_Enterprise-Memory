"""
Retrieval request and response models
"""

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_serializer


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
    ingestion_id: str | None = Field(
        default=None,
        description="Optional upload-level ingestion_id to filter by all documents in that upload/batch",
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
            "to identify the best-matching Standard Approach. "
            "The selected SA slug is returned in the response's selected_sa field."
        ),
    )
    arc_retrieval: bool = Field(
        default=False,
        description=(
            "Enable ARC solution retrieval. "
            "When true, performs LLM-based selection from top vector search candidates "
            "to identify the best-matching ARC solution. "
            "The full solution JSON is returned in the response's arc_solution field."
        ),
    )

    @field_validator("next_token")
    @classmethod
    def validate_next_token(cls, v: int | None) -> int | None:
        if v is not None and v > 100:
            raise ValueError(
                f"next_token={v} exceeds the maximum allowed page number of 100. "
                "Please reduce chunk_limit or refine the search query to narrow results."
            )
        return v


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

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Omit source_id and topic_name from the response when they are None."""
        data = handler(self)
        if data.get("source_id") is None:
            data.pop("source_id", None)
        if data.get("topic_name") is None:
            data.pop("topic_name", None)
        return data


class RetrievalResponse(BaseModel):
    """Response model for document retrieval"""

    search_query: str
    total_results: int
    current_page: int
    chunks_per_page: int
    total_pages: int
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
    arc_solution: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Full ARC solution response JSON for the selected solution. "
            "Only present when arc_retrieval=true in the request and a valid solution is selected."
        ),
    )

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Include flow-specific fields only when their retrieval flag is active."""
        data = handler(self)
        if self.metadata.get("method_one_retrieval"):
            data["selected_sa"] = self.selected_sa
            data["sa_plan"] = self.sa_plan
        else:
            data.pop("selected_sa", None)
            data.pop("sa_plan", None)
        if self.metadata.get("arc_retrieval"):
            data["arc_solution"] = self.arc_solution
        else:
            data.pop("arc_solution", None)
        return data