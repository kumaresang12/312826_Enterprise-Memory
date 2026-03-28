"""
Batch Ingestion Service - Batch document processing
Handles concurrent ingestion of multiple documents with Kafka integration
"""

import asyncio
import io
import logging
import uuid
from datetime import datetime
from typing import Any

from fastapi import UploadFile

from ..core.adapters import get_minio_adapter
from ..core.orchestrators.batch_ingestion_orchestrator import get_batch_ingestion_orchestrator
from ..models.ingestion import (
    DocumentInfo,
    IngestionResponse,
    IngestionStatus,
    PresignedUrlResponse,
)
from ..repositories.ingestion_repository import IngestionRepository
from .document_version_service import DocumentVersionService

logger = logging.getLogger(__name__)


class BatchIngestionService:
    """
    Production-grade batch ingestion service with:
    - Sequential file uploads to MinIO
    - Batch Kafka event emission
    - Database record creation
    - Redis caching for fast status queries
    - Error handling and partial failure support
    """

    def __init__(self, repository: IngestionRepository = None):
        self.repository = repository or IngestionRepository()
        self.orchestrator = get_batch_ingestion_orchestrator()
        self.minio = get_minio_adapter()
        self.version_service = DocumentVersionService(repository)

    async def ingest_batch(
        self,
        files: list[UploadFile],
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str = None,
        trace_id: str = None,
        source_id: str = None,
        document_ids: list[str] = None,
        metadata: dict[str, Any] = None,
        litellm_proxy_url: str = None,
        litellm_team_id: str = None,
        litellm_team_key: str = None,
        embedding_model: str = None,
        chunking_strategy: str = None,
        should_generate_presigned_url: bool = False,
        presigned_url_expiry_minutes: int = 60,
    ) -> IngestionResponse:
        """
        Process batch of documents for ingestion

        Workflow:
        1. Validate tenant configuration
        2. Generate batch_id and individual ingestion_ids
        3. Upload all files to MinIO in parallel
        4. Generate presigned URLs (if enabled)
        5. Create database records for each file
        6. Cache metadata in Redis
        7. Emit batch events to Kafka for async processing

        Args:
            files: List of uploaded files
            tenant_id: Tenant identifier
            classification_context: Classification context (SOP, FAQ, etc.)
            language: Language code (EN, ES, etc.)
            ingestion_id: Batch-level ingestion ID for grouping (required for amendments)
            trace_id: Request trace ID for monitoring
            source_id: Source/use case identifier
            document_ids: List of document ID(s) for amendments (must match files count, requires ingestion_id)
            litellm_proxy_url: LiteLLM proxy URL
            litellm_team_id: Tenant's LiteLLM team ID
            litellm_team_key: Tenant's LiteLLM API key
            embedding_model: Model to use for embeddings
            chunking_strategy: Document chunking strategy
            should_generate_presigned_url: Whether to generate presigned URLs
            presigned_url_expiry_minutes: Presigned URL expiry time
            metadata: Additional metadata for all documents

        Returns:
            IngestionResponse with detailed status for all documents
        """
        # Validate: document_id requires ingestion_id
        if document_ids and not ingestion_id:
            raise ValueError(
                "ingestion_id is required when document_id is provided for amendments. "
                "You must specify which batch the amendments belong to."
            )
        
        # Use provided ingestion_id or generate new one
        ingestion_id = ingestion_id or str(uuid.uuid4())
        created_at = datetime.utcnow()

        # Prepare ingestion_id-driven version series in Postgres.
        # This ensures that all documents created in this ingestion_id share the
        # same version and that older snapshots are marked non-latest.
        batch_version = await self.version_service.prepare_batch_for_ingestion(
            ingestion_id=ingestion_id,
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
        )

        # Get bucket from environment
        import os

        bucket = os.getenv("MINIO_BUCKET_DOCUMENTS", "enterprise-memory-documents")

        logger.info(
            f"🚀 Starting batch ingestion: ingestion_id={ingestion_id}, "
            f"tenant={tenant_id}, files_count={len(files)}, bucket={bucket}"
        )

        # Initialize counters
        documents: list[DocumentInfo] = []
        successful_uploads = 0
        failed_uploads = 0
        kafka_events = []

        # Process each file
        for idx, file in enumerate(files):
            # Get document_id for this file (if provided for amendment)
            document_id_for_amendment = document_ids[idx] if document_ids and idx < len(document_ids) else None

            try:
                logger.info(f"📄 Processing file {idx + 1}/{len(files)}: {file.filename}")
                if document_id_for_amendment:
                    logger.info(f"🔄 Amendment mode: document_id={document_id_for_amendment}")

                # Read file content
                file_content = await file.read()
                file_size = len(file_content)

                # Validate file
                if file_size == 0:
                    raise ValueError("File is empty")

                if file_size > 100 * 1024 * 1024:  # 100MB limit
                    raise ValueError(f"File too large: {file_size} bytes")

                # Temporary document_id for MinIO path (will be replaced by version service)
                temp_document_id = document_id_for_amendment or str(uuid.uuid4())

                # Upload to MinIO with ingestion_id/document_id structure
                minio_path = f"{tenant_id}/{classification_context}/{language}/{ingestion_id}/{temp_document_id}/{file.filename}"

                upload_success = await self._upload_to_minio(
                    bucket=bucket,
                    object_name=minio_path,
                    file_content=file_content,
                    content_type=file.content_type or "application/octet-stream",
                )

                if not upload_success:
                    raise Exception("MinIO upload failed")

                logger.info(f"✅ Uploaded to MinIO: {minio_path}")

                # Generate presigned URL if enabled
                presigned_url_info = None
                if should_generate_presigned_url:
                    try:
                        # Run synchronous operation in executor
                        loop = asyncio.get_running_loop()
                        presigned_url_info = await loop.run_in_executor(
                            None,
                            lambda: self.minio.generate_presigned_url_with_metadata(
                                bucket=bucket,
                                object_name=minio_path,
                                expires_in_minutes=presigned_url_expiry_minutes,
                            ),
                        )
                        if presigned_url_info:
                            logger.info(
                                f"✅ Generated presigned URL for {ingestion_id}, "
                                f"expires in {presigned_url_expiry_minutes} minutes"
                            )
                    except Exception as url_error:
                        logger.warning(f"⚠️ Failed to generate presigned URL: {url_error}")

                # Use version service to prepare document with proper versioning
                try:
                    document_id, version = await self.version_service.prepare_document_for_ingestion(
                        ingestion_id=ingestion_id,
                        document_id=document_id_for_amendment,
                        tenant_id=tenant_id,
                        classification_context=classification_context,
                        language=language,
                        filename=file.filename,
                        file_size=file_size,
                        minio_path=minio_path,
                        source_id=source_id,
                        batch_version=batch_version,
                    )
                    logger.info(
                        f"✅ Document prepared: document_id={document_id}, version={version}"
                    )
                except ValueError as ve:
                    # Document not found for amendment
                    raise Exception(f"Amendment failed: {str(ve)}")
                except Exception as ve_error:
                    raise Exception(f"Failed to prepare document version: {str(ve_error)}")

                # Cache individual document metadata in Redis
                # Using document_id as the cache key for individual document tracking
                cache_key = f"document:{document_id}"
                self.orchestrator.redis.set(
                    cache_key,
                    {
                        "document_id": document_id,
                        "ingestion_id": ingestion_id,
                        "tenant_id": tenant_id,
                        "filename": file.filename,
                        "file_size": file_size,
                        "minio_path": minio_path,
                        "classification_context": classification_context,
                        "language": language,
                        "status": "PENDING",
                        "created_at": datetime.utcnow().isoformat(),
                    },
                    ttl=86400,
                )
                logger.debug(f"✅ Cached document metadata: {document_id}")

                # Prepare Kafka event with tenant credentials and version info
                kafka_event = {
                    "event_type": "DOCUMENT_INGESTION",
                    "ingestion_id": ingestion_id,
                    "document_id": document_id,
                    "version": version,
                    "tenant_id": tenant_id,
                    "minio_path": minio_path,
                    "filename": file.filename,
                    "file_size": file_size,
                    "classification_context": classification_context,
                    "language": language,
                    # Tenant credentials for consumer
                    "litellm_proxy_url": litellm_proxy_url,
                    "litellm_team_id": litellm_team_id,
                    "litellm_team_key": litellm_team_key,
                    "embedding_model": embedding_model,
                    "chunking_strategy": chunking_strategy,
                    # Tracking IDs
                    "trace_id": trace_id,
                    "source_id": source_id,
                    # Metadata
                    "metadata": metadata or {},
                    "timestamp": datetime.utcnow().isoformat(),
                    "status": "PENDING",
                    "retry_count": 0,
                    # Presigned URL info
                    "presigned_url": presigned_url_info.url if presigned_url_info else None,
                    "presigned_url_expires_at": presigned_url_info.expires_at.isoformat()
                    if presigned_url_info
                    else None,
                }
                kafka_events.append(kafka_event)

                # Build presigned URL response if available
                presigned_url_response = None
                if presigned_url_info:
                    presigned_url_response = PresignedUrlResponse(
                        presigned_url=presigned_url_info.url,
                        url_expires_at=presigned_url_info.expires_at.isoformat(),
                        url_expires_in_seconds=presigned_url_expiry_minutes * 60,
                        bucket=bucket,
                        object_name=minio_path,
                        file_size=file_size,
                        content_type=file.content_type or "application/octet-stream",
                    )

                # Add to successful documents
                documents.append(
                    DocumentInfo(
                        document_id=document_id,
                        filename=file.filename,
                        file_size=file_size,
                        status=IngestionStatus.PENDING,
                        version=version,
                        is_latest=True,
                        minio_path=minio_path,
                        kafka_published=False,  # Will be updated after Kafka publish
                        presigned_url_info=presigned_url_response,
                    )
                )
                successful_uploads += 1

            except Exception as e:
                logger.error(f"❌ Failed to process file {file.filename}: {e}", exc_info=True)
                failed_uploads += 1

                # Use temp_document_id or generate a failure ID
                failed_doc_id = temp_document_id if 'temp_document_id' in locals() else str(uuid.uuid4())

                # Add failed document record
                documents.append(
                    DocumentInfo(
                        document_id=failed_doc_id,
                        filename=file.filename,
                        file_size=0,
                        status=IngestionStatus.FAILED,
                        version=batch_version,
                        is_latest=False,
                        minio_path="",
                        kafka_published=False,
                        error_message=str(e),
                    )
                )

        # Resolve collection_name based on source_id
        collection_name = None
        if source_id or tenant_id:
            from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import (
                resolve_collection_name,
            )

            try:
                collection_name = resolve_collection_name(
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    source_id=source_id,
                )
                logger.info(f"📍 Resolved collection name: {collection_name}")
            except Exception as e:
                logger.warning(f"Failed to resolve collection name: {e}")

        # Add source_id and collection_name to all documents
        for doc in documents:
            doc.source_id = source_id
            doc.collection_name = collection_name

        # Calculate batch-level status
        from src.reinvention_ai_enterprise_memory.models.ingestion import calculate_batch_status

        batch_status = calculate_batch_status(documents)

        # Emit batch events to Kafka
        kafka_summary = None
        if kafka_events:
            logger.info(f"📤 Publishing {len(kafka_events)} events to Kafka...")
            kafka_summary = self.orchestrator.emit_batch_ingestion_events(kafka_events)

            # Mark successfully published events
            successful_ids = kafka_summary.get("successful_ids", [])
            logger.info(
                f"🔍 Kafka publish summary: {kafka_summary.get('successful')}/{kafka_summary.get('total')} successful, successful_ids={successful_ids}"
            )
            if successful_ids:
                for doc in documents:
                    if doc.document_id in successful_ids:
                        doc.kafka_published = True
                        logger.info(
                            f"✅ Marked kafka_published=True for document {doc.document_id}"
                        )
                        # Persist kafka_published flag to database
                        self.repository.update_kafka_published(
                            document_id=doc.document_id,
                            tenant_id=tenant_id,
                            classification_context=classification_context,
                            language=language,
                            kafka_published=True,
                        )

        # Cache ingestion-level summary for status queries
        ingestion_cache_key = f"ingestion:{ingestion_id}"
        self.orchestrator.redis.set(
            ingestion_cache_key,
            {
                "ingestion_id": ingestion_id,
                "tenant_id": tenant_id,
                "classification_context": classification_context,
                "language": language,
                "total_documents": len(files),
                "successful_uploads": successful_uploads,
                "failed_uploads": failed_uploads,
                "document_ids": [doc.document_id for doc in documents],
                "created_at": created_at.isoformat(),
                "status": "PROCESSING" if successful_uploads > 0 else "FAILED",
            },
            ttl=86400,
        )
        logger.info(f"✅ Cached ingestion summary: {ingestion_id}")

        # Build unified response
        response = IngestionResponse(
            ingestion_id=ingestion_id,
            ingestion_status=batch_status,
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            source_id=source_id,
            collection_name=collection_name,
            total_documents=len(files),
            successful_uploads=successful_uploads,
            failed_uploads=failed_uploads,
            documents=documents,
            created_at=created_at.isoformat(),
            message=(
                f"Ingestion completed. {successful_uploads}/{len(files)} document(s) uploaded successfully. "
                f"{'Processing asynchronously via Kafka.' if kafka_summary and kafka_summary.get('successful', 0) > 0 else 'Kafka unavailable - processing may be delayed.'}"
            ),
            metadata={
                "kafka_summary": kafka_summary,
                "trace_id": trace_id,
            },
        )

        logger.info(
            f"✅ Batch ingestion completed: ingestion_id={ingestion_id}, "
            f"successful={successful_uploads}, failed={failed_uploads}"
        )

        return response

    async def _upload_to_minio(
        self, bucket: str, object_name: str, file_content: bytes, content_type: str
    ) -> bool:
        """
        Upload file to MinIO

        Args:
            bucket: Bucket name
            object_name: Object path
            file_content: File content as bytes
            content_type: MIME type

        Returns:
            bool: Success status
        """
        try:
            file_stream = io.BytesIO(file_content)

            # Run synchronous MinIO operation in executor to avoid blocking
            loop = asyncio.get_running_loop()
            success = await loop.run_in_executor(
                None,
                lambda: self.minio.upload_document(
                    bucket=bucket,
                    object_name=object_name,
                    file_data=file_stream,
                    file_size=len(file_content),
                    content_type=content_type,
                ),
            )

            return success

        except Exception as e:
            logger.error(f"❌ MinIO upload error for {object_name}: {e}")
            return False

    async def get_batch_status(
        self, batch_id: str, tenant_id: str, classification_context: str, language: str
    ) -> dict[str, Any]:
        """
        Get status of all documents in a batch

        Args:
            batch_id: Batch identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            dict: Batch status summary
        """
        try:
            # Try cache first
            cached_status = self.orchestrator.get_batch_status_from_cache(batch_id)
            if cached_status:
                logger.debug(f"✅ Retrieved batch status from cache: {batch_id}")
                return cached_status

            # Fallback to database
            logger.debug(f"⚠️ Cache miss, querying database for batch: {batch_id}")
            db_status = await self.repository.get_batch_status_from_db(batch_id)

            if db_status:
                # Update cache
                self.orchestrator.cache_batch_metadata(
                    batch_id=batch_id,
                    ingestions=db_status.get("documents", []),
                    tenant_id=db_status.get("tenant_id"),
                    classification_context=db_status.get("classification_context"),
                    language=db_status.get("language"),
                    ttl_seconds=3600,  # 1 hour
                )
                return db_status

            logger.warning(f"⚠️ Batch not found: {batch_id}")
            return {}

        except Exception as e:
            logger.error(f"❌ Error getting batch status for {batch_id}: {e}", exc_info=True)
            return {}

    def close(self):
        """Close database connections and cleanup resources"""
        try:
            if self.repository:
                self.repository.close()
                logger.debug("✅ Repository closed")
        except Exception as e:
            logger.error(f"Error closing batch ingestion service: {e}")


def get_batch_ingestion_service() -> BatchIngestionService:
    """Factory function to get batch ingestion service instance"""
    return BatchIngestionService()
