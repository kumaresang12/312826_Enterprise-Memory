"""
Data models for ingestion requests and responses

Enhanced with batch ingestion support and Kafka integration
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_serializer


class IngestionStatus(str, Enum):
    """Ingestion status enumeration"""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class PresignedUrlResponse(BaseModel):
    """
    Response model for pre-signed URL information.

    **Business Justification**:
    Downstream systems need secure, time-limited access to raw document content beyond semantic representations.

    **Security**:
    - URLs expire after configured time (default: 24 hours)
    - URLs are cryptographically signed - cannot be forged
    - Works in both local (MinIO) and production environments
    """

    presigned_url: str = Field(..., description="Pre-signed GET URL for secure document download")
    url_expires_at: str = Field(..., description="ISO 8601 UTC timestamp when URL expires")
    url_expires_in_seconds: int = Field(
        ..., description="Seconds until URL expiration (useful for consumer-side countdown)"
    )
    bucket: str | None = Field(None, description="Storage bucket name")
    object_name: str | None = Field(None, description="Full object path in storage")
    file_size: int | None = Field(None, description="File size in bytes")
    content_type: str | None = Field(None, description="MIME type of the document")

    class Config:
        json_schema_extra = {
            "example": {
                "presigned_url": "https://minio.example.com/bucket/tenant/context/lang/id/doc.pdf?X-Amz-Signature=...",
                "url_expires_at": "2026-02-17T10:30:00+00:00",
                "url_expires_in_seconds": 86400,
                "bucket": "enterprise-memory-documents",
                "object_name": "tenant1/SOP/EN/abc-123/document.pdf",
                "file_size": 1024000,
                "content_type": "application/pdf",
            }
        }


class DocumentInfo(BaseModel):
    """Information about an individual document in an ingestion"""

    document_id: str = Field(..., description="Unique document identifier")
    filename: str = Field(..., description="Uploaded filename")
    file_size: int = Field(..., description="File size in bytes")
    status: IngestionStatus = Field(..., description="Current document processing status")
    version: int = Field(0, description="Document version number (0 for new, incremented for amendments)")
    is_latest: bool = Field(True, description="Whether this is the latest version of the document")
    source_id: str | None = Field(
        None, description="Source/Project ID (e.g., PR_141644_03) for project-based routing"
    )
    collection_name: str | None = Field(
        None, description="Milvus collection name where document is stored"
    )
    minio_path: str | None = Field(None, description="Path in MinIO storage")
    kafka_published: bool = Field(default=False, description="Whether event was published to Kafka")
    chunks_count: int | None = Field(
        None, description="Number of chunks created (after processing)"
    )
    error_message: str | None = Field(None, description="Error message if processing failed")

    # Pre-signed URL for raw document access
    presigned_url_info: PresignedUrlResponse | None = Field(
        None, description="Pre-signed URL information for secure raw document download"
    )

    class Config:
        use_enum_values = True

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Omit fields from the response when they are None."""
        data = handler(self)
        if data.get("source_id") is None:
            data.pop("source_id", None)
        if data.get("collection_name") is None:
            data.pop("collection_name", None)
        if data.get("minio_path") is None:
            data.pop("minio_path", None)
        if data.get("chunks_count") is None:
            data.pop("chunks_count", None)
        if data.get("error_message") is None:
            data.pop("error_message", None)
        if data.get("presigned_url_info") is None:
            data.pop("presigned_url_info", None)
        return data


def calculate_batch_status(documents: list["DocumentInfo"]) -> str:
    """
    Calculate overall batch status based on individual document statuses.

    Logic:
    - If ANY document is PENDING or PROCESSING → batch status = PENDING
    - Else if ANY document is FAILED → batch status = FAILED
    - Else if ALL documents are COMPLETED → batch status = COMPLETED

    Args:
        documents: List of DocumentInfo objects

    Returns:
        Batch-level status string
    """
    if not documents:
        return IngestionStatus.PENDING.value

    statuses = [doc.status for doc in documents]

    # Check for any pending or processing documents
    if any(
        status in [IngestionStatus.PENDING.value, IngestionStatus.PROCESSING.value]
        for status in statuses
    ):
        return IngestionStatus.PENDING.value

    # Check for any failed documents (when no pending/processing)
    if any(status == IngestionStatus.FAILED.value for status in statuses):
        return IngestionStatus.FAILED.value

    # All documents must be completed
    return IngestionStatus.COMPLETED.value


class IngestionResponse(BaseModel):
    """Unified response model for ingestion (single or batch)"""

    ingestion_id: str = Field(..., description="Unique ingestion/upload identifier")
    ingestion_status: str = Field(
        ...,
        description="Overall batch status: PENDING if any document is pending/processing, FAILED if any failed (and none pending), COMPLETED if all completed",
    )
    tenant_id: str = Field(..., description="Tenant identifier")
    classification_context: str = Field(..., description="Classification context (SOP, FAQ, etc.)")
    language: str = Field(..., description="Language code (EN, ES, etc.)")
    source_id: str | None = Field(
        None, description="Source/Project ID (e.g., PR_141644_03) for project-based routing"
    )
    collection_name: str | None = Field(
        None, description="Milvus collection name where documents are stored"
    )
    total_documents: int = Field(..., description="Total number of documents in this ingestion")
    successful_uploads: int = Field(..., description="Number of successfully uploaded documents")
    failed_uploads: int = Field(..., description="Number of failed uploads")
    documents: list[DocumentInfo] = Field(..., description="List of documents in this ingestion")
    created_at: str = Field(..., description="Ingestion timestamp (ISO 8601)")
    message: str = Field(..., description="Status message")

    # Additional metadata
    metadata: dict[str, Any] | None = Field(default_factory=dict, description="Additional metadata")

    class Config:
        use_enum_values = True
        json_schema_extra = {
            "example": {
                "ingestion_id": "550e8400-e29b-41d4-a716-446655440000",
                "ingestion_status": "COMPLETED",
                "tenant_id": "tenant-123",
                "classification_context": "SOP",
                "language": "EN",
                "total_documents": 1,
                "successful_uploads": 1,
                "failed_uploads": 0,
                "documents": [
                    {
                        "document_id": "123e4567-e89b-12d3-a456-426614174000",
                        "filename": "document.pdf",
                        "file_size": 1024000,
                        "status": "COMPLETED",
                        "minio_path": "tenant-123/SOP/EN/550e8400-e29b-41d4-a716/123e4567-e89b-12d3-a456/document.pdf",
                        "kafka_published": False,
                        "chunks_count": 15,
                    }
                ],
                "created_at": "2026-02-23T10:30:00Z",
                "message": "Ingestion completed successfully. 1 document(s) processed.",
            }
        }

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Omit metadata from the response when it is empty or None."""
        data = handler(self)
        if data.get("source_id") is None:
            data.pop("source_id", None)
        if data.get("collection_name") is None:
            data.pop("collection_name", None)
        if not data.get("metadata"):
            data.pop("metadata", None)
        return data


class IngestionStatusResponse(BaseModel):
    """Response model for ingestion status query"""

    ingestion_id: str = Field(..., description="Ingestion/upload identifier")
    tenant_id: str
    classification_context: str
    language: str
    source_id: str | None = Field(
        None, description="Source/Project ID (e.g., PR_141644_03) for project-based routing"
    )
    collection_name: str | None = Field(
        None, description="Milvus collection name where documents are stored"
    )
    total_documents: int = Field(..., description="Total documents in this ingestion")
    completed_count: int = Field(0, description="Number of completed documents")
    processing_count: int = Field(0, description="Number of processing documents")
    failed_count: int = Field(0, description="Number of failed documents")
    pending_count: int = Field(0, description="Number of pending documents")
    documents: list[DocumentInfo] = Field(..., description="Status of each document")
    created_at: str
    updated_at: str | None = None
    metadata: dict[str, Any] | None = Field(default_factory=dict, description="Additional metadata")

    class Config:
        use_enum_values = True

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        """Omit fields from the response when they are None or empty."""
        data = handler(self)
        if data.get("source_id") is None:
            data.pop("source_id", None)
        if data.get("collection_name") is None:
            data.pop("collection_name", None)
        if data.get("updated_at") is None:
            data.pop("updated_at", None)
        if not data.get("metadata"):
            data.pop("metadata", None)
        if data.get("presigned_url_info") is None:
            data.pop("presigned_url_info", None)
        if data.get("batch_info") is None:
            data.pop("batch_info", None)
        return data
