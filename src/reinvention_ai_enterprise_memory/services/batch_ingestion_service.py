"""
Batch Ingestion Service - Batch document processing
Handles concurrent ingestion of multiple documents with Kafka integration
"""

import asyncio
import logging
import os
import uuid
import time
import math
from datetime import datetime
from time import perf_counter
from typing import Any, BinaryIO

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
from ..utils.event_emitters import (
    emit_ingestion_amendment_detected_event,
    emit_kafka_event_published_event,
    emit_kafka_publish_failed_event,
    emit_minio_upload_completed_event,
)

try:
    import psutil
except Exception:  # pragma: no cover - optional dependency in some environments
    psutil = None

logger = logging.getLogger(__name__)


class BatchIngestionService:
    """
    Production-grade batch ingestion service with:
    - Bounded-concurrency uploads to MinIO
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
        self._version_prepare_lock = asyncio.Lock()
        self.serialize_version_prepare = (
            os.getenv("SERIALIZE_VERSION_PREPARE", "true").lower() == "true"
        )
        self.max_concurrent_uploads = max(
            1, int(os.getenv("MAX_CONCURRENT_UPLOADS", "8"))
        )
        self.multipart_threshold_bytes = int(
            os.getenv("MULTIPART_THRESHOLD_BYTES", str(5 * 1024 * 1024))
        )
        self.multipart_part_size_bytes = int(
            os.getenv("MULTIPART_PART_SIZE_BYTES", str(8 * 1024 * 1024))
        )
        self.multipart_target_parts = max(
            2, int(os.getenv("MULTIPART_TARGET_PARTS", "2"))
        )
        self.upload_resource_sampling_enabled = (
            os.getenv("UPLOAD_RESOURCE_SAMPLING_ENABLED", "true").lower() == "true"
        )
        self.upload_timing_prints_enabled = (
            os.getenv("UPLOAD_TIMING_PRINTS_ENABLED", "false").lower() == "true"
        )
        self.resource_sample_interval_seconds = float(
            os.getenv("UPLOAD_RESOURCE_SAMPLE_INTERVAL_SECONDS", "0.5")
        )

    async def ingest_batch(
        self,
        files: list[UploadFile],
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str = None,
        trace_id: str = None,
        transaction_id: str | None = None,
        jwt_token: str | None = None,
        source_id: str = None,
        document_ids: list[str] = None,
        metadata: dict[str, Any] = None,
        litellm_proxy_url: str = None,
        litellm_team_id: str = None,
        litellm_team_key: str = None,
        embedding_model: str = None,
        chunking_strategy: str = None,
        embedding_batch_size: int = None,
        embedding_max_text_chars: int = None,
        embedding_request_connect_timeout: int = None,
        embedding_request_read_timeout: int = None,
        embedding_request_timeout_retries: int = None,
        embedding_input_type: str = None,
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
            embedding_batch_size: Number of embeddings to process in a single batch request
            embedding_max_text_chars: Maximum characters per text chunk for embedding generation
            embedding_request_connect_timeout: Connection timeout in seconds for embedding API requests
            embedding_request_read_timeout: Read timeout in seconds for embedding API responses
            embedding_request_timeout_retries: Number of retry attempts for failed embedding requests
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
        bucket = os.getenv("MINIO_BUCKET_DOCUMENTS", "enterprise-memory-documents")

        logger.info(
            f"🚀 Starting batch ingestion: ingestion_id={ingestion_id}, "
            f"tenant={tenant_id}, files_count={len(files)}, bucket={bucket}"
        )
        logger.info(
            f"⚙️ Upload config: max_concurrent_uploads={self.max_concurrent_uploads}, "
            f"multipart_threshold_bytes={self.multipart_threshold_bytes}, "
            f"multipart_part_size_bytes={self.multipart_part_size_bytes}, "
            f"multipart_target_parts={self.multipart_target_parts}, "
            f"serialize_version_prepare={self.serialize_version_prepare}, "
            f"upload_resource_sampling_enabled={self.upload_resource_sampling_enabled}, "
            f"upload_timing_prints_enabled={self.upload_timing_prints_enabled}, "
            f"resource_sample_interval_seconds={self.resource_sample_interval_seconds}"
        )

        # Initialize counters
        documents: list[DocumentInfo] = []
        successful_uploads = 0
        failed_uploads = 0
        kafka_events = []
        minio_upload_batch_started_at = datetime.utcnow()
        minio_upload_batch_perf_start = perf_counter()
        total_upload_only_seconds = 0.0
        minio_upload_metrics: list[dict[str, Any]] = []

        effective_upload_concurrency = max(1, min(self.max_concurrent_uploads, len(files)))
        upload_semaphore = asyncio.Semaphore(effective_upload_concurrency)
        upload_stop_event = asyncio.Event()
        resource_sampler_task = None
        if self.upload_resource_sampling_enabled:
            resource_sampler_task = asyncio.create_task(
                self._sample_upload_resources(upload_stop_event)
            )
        resource_summary: dict[str, Any] = {
            "enabled": False,
            "reason": "sampling-disabled",
        }

        upload_tasks = []

        async def _run_file_task(idx: int, file: UploadFile) -> tuple[int, Any]:
            """Run one file pipeline task and keep its index for stable error mapping."""
            try:
                result = await self._process_single_file(
                    idx=idx,
                    upload_file=file,
                    ingestion_id=ingestion_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    bucket=bucket,
                    batch_version=batch_version,
                    source_id=source_id,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                    jwt_token=jwt_token,
                    litellm_proxy_url=litellm_proxy_url,
                    litellm_team_id=litellm_team_id,
                    litellm_team_key=litellm_team_key,
                    embedding_model=embedding_model,
                    chunking_strategy=chunking_strategy,
                    embedding_batch_size=embedding_batch_size,
                    embedding_max_text_chars=embedding_max_text_chars,
                    embedding_request_connect_timeout=embedding_request_connect_timeout,
                    embedding_request_read_timeout=embedding_request_read_timeout,
                    embedding_request_timeout_retries=embedding_request_timeout_retries,
                    embedding_input_type=embedding_input_type,
                    should_generate_presigned_url=should_generate_presigned_url,
                    presigned_url_expiry_minutes=presigned_url_expiry_minutes,
                    metadata=metadata,
                    upload_semaphore=upload_semaphore,
                    document_id_for_amendment=(
                        document_ids[idx]
                        if document_ids and idx < len(document_ids)
                        else None
                    ),
                )
                return idx, result
            except Exception as e:
                return idx, e

        try:
            upload_tasks = [
                asyncio.create_task(_run_file_task(idx, file))
                for idx, file in enumerate(files)
            ]

            # Process tasks as they complete; uploads run concurrently and are bounded by semaphore.
            for completed_task in asyncio.as_completed(upload_tasks):
                idx, result = await completed_task

                if isinstance(result, Exception):
                    failed_uploads += 1
                    file = files[idx]
                    documents.append(
                        DocumentInfo(
                            document_id=str(uuid.uuid4()),
                            filename=file.filename,
                            file_size=0,
                            status=IngestionStatus.FAILED,
                            version=batch_version,
                            is_latest=False,
                            minio_path="",
                            kafka_published=False,
                            error_message=str(result),
                        )
                    )
                    minio_upload_metrics.append(
                        {
                            "filename": file.filename,
                            "file_size_bytes": 0,
                            "object_name": "",
                            "upload_started_at": None,
                            "upload_ended_at": None,
                            "upload_elapsed_ms": None,
                            "status": "FAILED",
                            "error": str(result),
                        }
                    )
                    continue

                minio_upload_metrics.append(result["upload_metric"])
                documents.append(result["document"])

                if result["success"]:
                    successful_uploads += 1
                    kafka_events.append(result["kafka_event"])
                else:
                    failed_uploads += 1
            
        finally:
            for upload_task in upload_tasks:
                if not upload_task.done():
                    upload_task.cancel()

            if upload_tasks:
                await asyncio.gather(*upload_tasks, return_exceptions=True)

            upload_stop_event.set()
            if resource_sampler_task:
                try:
                    resource_summary = await asyncio.wait_for(resource_sampler_task, timeout=2)
                except asyncio.TimeoutError:
                    resource_sampler_task.cancel()
                    await asyncio.gather(resource_sampler_task, return_exceptions=True)
                    resource_summary = {
                        "enabled": False,
                        "reason": "sampler-timeout",
                    }
                except Exception as sampler_error:
                    resource_summary = {
                        "enabled": False,
                        "reason": f"sampler-error:{sampler_error}",
                    }

        minio_upload_batch_ended_at = datetime.utcnow()
        minio_upload_pipeline_elapsed_seconds = round(
            perf_counter() - minio_upload_batch_perf_start, 3
        )
        minio_upload_total_bytes = sum(
            metric.get("file_size_bytes", 0) for metric in minio_upload_metrics
        )

        upload_window_candidates = [
            metric
            for metric in minio_upload_metrics
            if metric.get("upload_started_perf") is not None
            and metric.get("upload_ended_perf") is not None
        ]
        if upload_window_candidates:
            upload_window_start = min(
                metric["upload_started_perf"] for metric in upload_window_candidates
            )
            upload_window_end = max(
                metric["upload_ended_perf"] for metric in upload_window_candidates
            )
            minio_upload_batch_elapsed_seconds = round(
                upload_window_end - upload_window_start, 3
            )
        else:
            minio_upload_batch_elapsed_seconds = minio_upload_pipeline_elapsed_seconds

        per_file_elapsed_ms_values = [
            metric.get("upload_elapsed_ms")
            for metric in minio_upload_metrics
            if metric.get("upload_elapsed_ms") is not None
        ]
        total_upload_elapsed_ms_sum = round(sum(per_file_elapsed_ms_values), 2)
        total_upload_elapsed_seconds_sum = round(total_upload_elapsed_ms_sum / 1000, 3)
        total_upload_only_seconds = minio_upload_batch_elapsed_seconds

        logger.info(
            f"📊 MinIO upload batch summary: "
            f"batch_upload_started_at={minio_upload_batch_started_at.isoformat()}, "
            f"batch_upload_ended_at={minio_upload_batch_ended_at.isoformat()}, "
            f"batch_upload_elapsed_seconds------>={minio_upload_batch_elapsed_seconds}, "
            f"batch_upload_pipeline_elapsed_seconds------>={minio_upload_pipeline_elapsed_seconds}, "
            f"total_upload_elapsed_ms_sum={total_upload_elapsed_ms_sum}, "
            f"total_upload_elapsed_seconds_sum={total_upload_elapsed_seconds_sum}, "
            f"files_count={len(minio_upload_metrics)}, "
            f"total_uploaded_size_bytes={minio_upload_total_bytes}, "
            f"resource_summary={resource_summary}"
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

            for published_event in kafka_summary.get("published_events", []):
                await emit_kafka_event_published_event(
                    tenant_id=published_event.get("tenant_id") or tenant_id,
                    trace_id=published_event.get("trace_id") or trace_id,
                    transaction_id=published_event.get("transaction_id") or transaction_id,
                    ingestion_id=published_event.get("ingestion_id") or ingestion_id,
                    kafka_topic=published_event.get("kafka_topic") or self.orchestrator.kafka_producer.topic,
                    partition=int(published_event.get("partition", 0)),
                    offset=int(published_event.get("offset", 0)),
                    retry_count=int(published_event.get("retry_count", 0)),
                )

            for failed_event in kafka_summary.get("failed_events", []):
                await emit_kafka_publish_failed_event(
                    tenant_id=failed_event.get("tenant_id") or tenant_id,
                    trace_id=failed_event.get("trace_id") or trace_id,
                    transaction_id=failed_event.get("transaction_id") or transaction_id,
                    ingestion_id=failed_event.get("ingestion_id") or ingestion_id,
                    kafka_topic=failed_event.get("kafka_topic") or self.orchestrator.kafka_producer.topic,
                    error=str(failed_event.get("error") or "Kafka publish failed"),
                    fallback_mode=str(failed_event.get("fallback_mode") or "sync_processing"),
                    retry_count=int(failed_event.get("retry_count", 0)),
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
                "status": "PENDING" if successful_uploads > 0 else "FAILED",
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
                f"Ingestion completed. {successful_uploads} document(s) uploaded successfully. "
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

    async def _process_single_file(
        self,
        idx: int,
        upload_file: UploadFile,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        bucket: str,
        batch_version: int,
        source_id: str | None,
        trace_id: str | None,
        transaction_id: str | None,
        jwt_token: str | None,
        litellm_proxy_url: str | None,
        litellm_team_id: str | None,
        litellm_team_key: str | None,
        embedding_model: str | None,
        chunking_strategy: str | None,
        embedding_batch_size: int | None,
        embedding_max_text_chars: int | None,
        embedding_request_connect_timeout: int | None,
        embedding_request_read_timeout: int | None,
        embedding_request_timeout_retries: int | None,
        embedding_input_type: str | None,
        should_generate_presigned_url: bool,
        presigned_url_expiry_minutes: int,
        metadata: dict[str, Any] | None,
        upload_semaphore: asyncio.Semaphore,
        document_id_for_amendment: str | None,
    ) -> dict[str, Any]:
        """Process a single file with bounded-concurrency MinIO upload."""
        temp_document_id = document_id_for_amendment or str(uuid.uuid4())
        filename = upload_file.filename
        file_size = 0
        minio_path = ""

        try:
            logger.debug(f"📄 Processing file {idx + 1}: {filename}")
            if document_id_for_amendment:
                logger.debug(f"🔄 Amendment mode: document_id={document_id_for_amendment}")

            file_size = await self._get_upload_file_size(upload_file)

            if file_size == 0:
                raise ValueError("File is empty")
            if file_size > 100 * 1024 * 1024:
                raise ValueError(f"File too large: {file_size} bytes")

            minio_path = (
                f"{tenant_id}/{classification_context}/{language}/{ingestion_id}/"
                f"{temp_document_id}/{filename}"
            )

            # Requirement: files over threshold use multipart.
            use_multipart = file_size > self.multipart_threshold_bytes
            part_size = self._resolve_part_size(file_size) if use_multipart else None

            minio_upload_started_at = datetime.utcnow()
            minio_upload_perf_start = perf_counter()
            

            async with upload_semaphore:
                upload_success = await self._upload_to_minio_stream(
                    bucket=bucket,
                    object_name=minio_path,
                    file_stream=upload_file.file,
                    file_size=file_size,
                    content_type=upload_file.content_type or "application/octet-stream",
                    part_size=part_size,
                )

            minio_upload_ended_at = datetime.utcnow()
            minio_upload_elapsed_ms = round(
                (perf_counter() - minio_upload_perf_start) * 1000, 2
            )
            

            upload_metric = {
                "filename": filename,
                "file_size_bytes": file_size,
                "object_name": minio_path,
                "upload_started_at": minio_upload_started_at.isoformat(),
                "upload_ended_at": minio_upload_ended_at.isoformat(),
                "upload_started_perf": minio_upload_perf_start,
                "upload_ended_perf": perf_counter(),
                "upload_elapsed_ms": minio_upload_elapsed_ms,
                "status": "SUCCESS" if upload_success else "FAILED",
                "multipart": use_multipart,
                "part_size_bytes": part_size,
            }

            if not upload_success:
                raise Exception("MinIO upload failed")

            await emit_minio_upload_completed_event(
                tenant_id=tenant_id,
                trace_id=trace_id,
                transaction_id=transaction_id,
                ingestion_id=ingestion_id,
                minio_path=minio_path,
                file_size_bytes=file_size,
            )

            presigned_url_info = None
            if should_generate_presigned_url:
                try:
                    loop = asyncio.get_running_loop()
                    presigned_url_info = await loop.run_in_executor(
                        None,
                        lambda: self.minio.generate_presigned_url_with_metadata(
                            bucket=bucket,
                            object_name=minio_path,
                            expires_in_minutes=presigned_url_expiry_minutes,
                        ),
                    )
                except Exception as url_error:
                    logger.warning(f"⚠️ Failed to generate presigned URL: {url_error}")

            try:
                if self.serialize_version_prepare:
                    # Serialize DB prep for stability under DDL/session contention.
                    async with self._version_prepare_lock:
                        document_id, version = await self.version_service.prepare_document_for_ingestion(
                            ingestion_id=ingestion_id,
                            document_id=document_id_for_amendment,
                            tenant_id=tenant_id,
                            classification_context=classification_context,
                            language=language,
                            filename=filename,
                            file_size=file_size,
                            minio_path=minio_path,
                            source_id=source_id,
                            batch_version=batch_version,
                        )
                else:
                    document_id, version = await self.version_service.prepare_document_for_ingestion(
                        ingestion_id=ingestion_id,
                        document_id=document_id_for_amendment,
                        tenant_id=tenant_id,
                        classification_context=classification_context,
                        language=language,
                        filename=filename,
                        file_size=file_size,
                        minio_path=minio_path,
                        source_id=source_id,
                        batch_version=batch_version,
                    )
            except ValueError as ve:
                raise Exception(f"Amendment failed: {str(ve)}")
            except Exception as ve_error:
                raise Exception(f"Failed to prepare document version: {str(ve_error)}")

            if document_id_for_amendment:
                await emit_ingestion_amendment_detected_event(
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                    ingestion_id=ingestion_id,
                    document_id=document_id,
                    new_version=version,
                )

            cache_key = f"document:{document_id}"
            self.orchestrator.redis.set(
                cache_key,
                {
                    "document_id": document_id,
                    "ingestion_id": ingestion_id,
                    "tenant_id": tenant_id,
                    "filename": filename,
                    "file_size": file_size,
                    "minio_path": minio_path,
                    "classification_context": classification_context,
                    "language": language,
                    "status": "PENDING",
                    "created_at": datetime.utcnow().isoformat(),
                },
                ttl=86400,
            )

            kafka_event = {
                "event_type": "DOCUMENT_INGESTION",
                "ingestion_id": ingestion_id,
                "document_id": document_id,
                "version": version,
                "tenant_id": tenant_id,
                "minio_path": minio_path,
                "filename": filename,
                "file_size": file_size,
                "classification_context": classification_context,
                "language": language,
                "litellm_proxy_url": litellm_proxy_url,
                "litellm_team_id": litellm_team_id,
                "litellm_team_key": litellm_team_key,
                "embedding_model": embedding_model,
                "chunking_strategy": chunking_strategy,
                "embedding_batch_size": embedding_batch_size,
                "embedding_max_text_chars": embedding_max_text_chars,
                "embedding_request_connect_timeout": embedding_request_connect_timeout,
                "embedding_request_read_timeout": embedding_request_read_timeout,
                "embedding_request_timeout_retries": embedding_request_timeout_retries,
                "embedding_input_type": embedding_input_type,
                "trace_id": trace_id,
                "source_id": source_id,
                "metadata": metadata or {},
                "timestamp": datetime.utcnow().isoformat(),
                "status": "PENDING",
                "retry_count": 0,
                "transaction_id": transaction_id,
                "jwt_token": jwt_token,
                "auth_context": {
                    "tenant_id": tenant_id,
                    "trace_id": trace_id,
                    "transaction_id": transaction_id,
                },
                "presigned_url": presigned_url_info.url if presigned_url_info else None,
                "presigned_url_expires_at": presigned_url_info.expires_at.isoformat()
                if presigned_url_info
                else None,
            }

            presigned_url_response = None
            if presigned_url_info:
                presigned_url_response = PresignedUrlResponse(
                    presigned_url=presigned_url_info.url,
                    url_expires_at=presigned_url_info.expires_at.isoformat(),
                    url_expires_in_seconds=presigned_url_expiry_minutes * 60,
                    bucket=bucket,
                    object_name=minio_path,
                    file_size=file_size,
                    content_type=upload_file.content_type or "application/octet-stream",
                )

            return {
                "success": True,
                "document": DocumentInfo(
                    document_id=document_id,
                    filename=filename,
                    file_size=file_size,
                    status=IngestionStatus.PENDING,
                    version=version,
                    is_latest=True,
                    minio_path=minio_path,
                    kafka_published=False,
                    presigned_url_info=presigned_url_response,
                ),
                "kafka_event": kafka_event,
                "upload_metric": upload_metric,
            }

        except Exception as e:
            logger.error(f"❌ Failed to process file {filename}: {e}", exc_info=True)
            return {
                "success": False,
                "document": DocumentInfo(
                    document_id=temp_document_id,
                    filename=filename,
                    file_size=file_size,
                    status=IngestionStatus.FAILED,
                    version=batch_version,
                    is_latest=False,
                    minio_path="",
                    kafka_published=False,
                    error_message=str(e),
                ),
                "kafka_event": None,
                "upload_metric": {
                    "filename": filename,
                    "file_size_bytes": file_size,
                    "object_name": minio_path,
                    "upload_started_at": None,
                    "upload_ended_at": None,
                    "upload_elapsed_ms": None,
                    "status": "FAILED",
                    "error": str(e),
                },
            }

    async def _get_upload_file_size(self, upload_file: UploadFile) -> int:
        """Get file size without loading the entire file into memory."""
        file_size = getattr(upload_file, "size", None)
        if file_size is not None:
            return int(file_size)

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, self._get_stream_size_and_rewind, upload_file.file
        )

    def _get_stream_size_and_rewind(self, file_stream: BinaryIO) -> int:
        """Compute stream size by seek/tell and rewind to the start."""
        current_position = file_stream.tell()
        file_stream.seek(0, os.SEEK_END)
        file_size = file_stream.tell()
        file_stream.seek(0)
        if current_position != 0:
            file_stream.seek(0)
        return int(file_size)

    def _resolve_part_size(self, file_size: int) -> int:
        """Pick a stable multipart part size and avoid tiny tail-part overhead."""
        min_s3_part_size = 5 * 1024 * 1024
        if file_size <= min_s3_part_size:
            return min_s3_part_size

        configured_part_size = max(min_s3_part_size, self.multipart_part_size_bytes)
        target_part_size = max(
            min_s3_part_size,
            math.ceil(file_size / self.multipart_target_parts),
        )

        # Choose the larger chunk to reduce number of multipart requests.
        part_size = max(configured_part_size, target_part_size)

        # Guarantee true multipart for files above threshold (part_size must be < file_size).
        if part_size >= file_size:
            part_size = max(min_s3_part_size, file_size - 1)

        return part_size

    async def _sample_upload_resources(
        self, stop_event: asyncio.Event
    ) -> dict[str, Any]:
        """Sample process RSS and CPU usage while uploads are running."""
        if psutil is None:
            logger.warning("⚠️ psutil not installed, upload resource sampling disabled")
            return {
                "enabled": False,
                "reason": "psutil-not-installed",
            }

        process = psutil.Process(os.getpid())
        cpu_samples: list[float] = []
        rss_samples_mb: list[float] = []
        process.cpu_percent(interval=None)

        while not stop_event.is_set():
            rss_mb = round(process.memory_info().rss / (1024 * 1024), 2)
            cpu_percent = round(process.cpu_percent(interval=None), 2)
            rss_samples_mb.append(rss_mb)
            cpu_samples.append(cpu_percent)
            await asyncio.sleep(self.resource_sample_interval_seconds)

        avg_cpu_percent = round(sum(cpu_samples) / len(cpu_samples), 2) if cpu_samples else 0.0
        peak_cpu_percent = max(cpu_samples) if cpu_samples else 0.0
        avg_rss_mb = round(sum(rss_samples_mb) / len(rss_samples_mb), 2) if rss_samples_mb else 0.0
        peak_rss_mb = max(rss_samples_mb) if rss_samples_mb else 0.0

        return {
            "enabled": True,
            "samples": len(cpu_samples),
            "avg_cpu_percent": avg_cpu_percent,
            "peak_cpu_percent": peak_cpu_percent,
            "avg_rss_mb": avg_rss_mb,
            "peak_rss_mb": peak_rss_mb,
        }

    async def _upload_to_minio_stream(
        self,
        bucket: str,
        object_name: str,
        file_stream: BinaryIO,
        file_size: int,
        content_type: str,
        part_size: int | None = None,
    ) -> bool:
        """
        Upload file stream to MinIO.

        Args:
            bucket: Bucket name
            object_name: Object path
            file_stream: File stream object
            file_size: Size in bytes
            content_type: MIME type
            part_size: Multipart part size in bytes when enabled

        Returns:
            bool: Success status
        """
        try:

            loop = asyncio.get_running_loop()

            def _upload() -> bool:
                file_stream.seek(0)
                return self.minio.upload_document(
                    bucket=bucket,
                    object_name=object_name,
                    file_data=file_stream,
                    file_size=file_size,
                    content_type=content_type,
                    part_size=part_size,
                )
                
            success = await loop.run_in_executor(None, _upload)
            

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
