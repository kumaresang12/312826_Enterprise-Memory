"""
Data models for project initialization requests and responses
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime


class ProjectInitRequest(BaseModel):
    """
    Request body for project initialization.

    Note: classification_context and language are sourced from request headers
    (classification-context, language) to be consistent with other endpoints.
    """

    project_id: Optional[str] = Field(
        default=None,
        description="Optional project identifier (format: PR_XXXXXX_XX, e.g. PR_123456_78). If provided, this value is used as the project_id; otherwise a new one is generated automatically.",
        examples=["PR_123456_78"],
    )
    project_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        pattern=r"^[A-Za-z0-9 _-]+$",
        description="Name of the project (alphanumeric characters, spaces, hyphens, and underscores only)",
        examples=["Customer Support SOP"],
    )
    description: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional project description",
        examples=["Project for customer support standard operating procedures"],
    )
    embedding_dimension: int = Field(
        default=1024,
        ge=1,
        le=10_000,
        description="Embedding vector dimension — must match the tenant's embedding model output size",
        examples=[1024, 1536, 3072],
    )


class ProjectInitResponse(BaseModel):
    """Response model for project initialization and project views"""
    project_id: str = Field(..., description="Unique project identifier")
    tenant_id: str = Field(..., description="Tenant identifier")
    project_name: str = Field(..., description="Name of the project")
    description: Optional[str] = Field(None, description="Project description")
    classification_context: str = Field(..., description="Classification context")
    language: str = Field(..., description="Language code")
    milvus_collection_name: str = Field(..., description="Name of the dedicated Milvus collection")
    status: str = Field(..., description="Project status (ACTIVE, INACTIVE)")
    message: str = Field(..., description="Status message")
    created_at: str = Field(..., description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Last update timestamp")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata (embedding_dimension, project_id, tenant_id)")


class ProjectErrorResponse(BaseModel):
    """Standard error response shape returned for 4xx and 5xx status codes"""
    detail: str = Field(..., description="Error detail message")


# ---------------------------------------------------------------------------
# Reusable response dicts using the `model` key so FastAPI generates both
# the Example Value tab and the full Schema tab in Swagger UI.
# This gives consuming front-end teams the complete field contract.
# ---------------------------------------------------------------------------

# responses= dict for POST /v1/projects/init
PROJECT_INIT_RESPONSES: dict = {
    201: {"description": "Project initialized successfully with a dedicated Milvus collection", "model": ProjectInitResponse},
    400: {"description": "Bad Request — missing required fields or invalid input", "model": ProjectErrorResponse},
    409: {"description": "Conflict — a project with the same name, tenant, context, and language already exists", "model": ProjectErrorResponse},
    422: {"description": "Unprocessable Entity — (tenant_id, classification_context) pair not found in em_tenant_configs (foreign key violation)", "model": ProjectErrorResponse},
    500: {"description": "Internal Server Error — failed to create Milvus collection or database error", "model": ProjectErrorResponse},
}
