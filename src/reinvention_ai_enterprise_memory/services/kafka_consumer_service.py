"""
Production-Grade Kafka Consumer Service - Document Ingestion Processor
Consumes ingestion events from Kafka and processes documents asynchronously with:
- Concurrent processing of multiple documents
- Graceful error handling and DLQ support
- Status tracking in PostgreSQL and Redis
- Embedding generation and storage in Milvus
- Full retry logic with exponential backoff

Run as: python -m src.reinvention_ai_enterprise_memory.services.kafka_consumer_service
"""

import asyncio
import json
import logging
import os
import signal
import sys
import time
from datetime import datetime
from typing import Any

from kafka import KafkaConsumer
from kafka.errors import KafkaError
from opentelemetry import trace as otel_trace
from src.reinvention_ai_enterprise_memory.utils import em_otel
from src.reinvention_ai_enterprise_memory.utils.event_emitters import (
    emit_chunking_completed_event,
    emit_document_parsing_completed_event,
    emit_document_parsing_failed_event,
    emit_embedding_completed_event,
    emit_embedding_failed_event,
    emit_embedding_token_usage_event,
    emit_ingestion_completed_event,
    emit_ingestion_dlq_routed_event,
    emit_ingestion_failed_event,
    emit_kafka_event_consumed_event,
    reset_event_jwt_token,
    set_event_jwt_token,
)

# Add project root to Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../")))

logger = logging.getLogger(__name__)
_tracer = otel_trace.get_tracer(__name__)


def _extract_file_format(filename: str | None) -> str:
    """Extract lowercase extension without dot; return unknown for missing extension."""
    if not filename:
        return "unknown"
    _, ext = os.path.splitext(filename)
    return ext.lower().lstrip(".") or "unknown"


class KafkaConsumerService:
    """
    Production Kafka consumer service for processing document ingestion events

    Features:
    - Consumes from configurable topic and consumer group
    - Manual offset commit for reliability (at-least-once delivery)
    - Concurrent processing of events with asyncio
    - Dead Letter Queue (DLQ) for failed events
    - Graceful shutdown with SIGINT/SIGTERM handling
    - Health monitoring and metrics
    """

    def __init__(self):
        # Consumer configuration
        self.consumer_id = os.getenv("CONSUMER_ID", f"consumer-{os.getpid()}")
        self.brokers = os.getenv("KAFKA_BROKERS", "localhost:9092").split(",")
        self.topic = os.getenv("KAFKA_TOPIC_INGESTION", "document.ingestion.events")
        self.dlq_topic = os.getenv("KAFKA_TOPIC_DLQ", "document.ingestion.dlq")
        self.consumer_group = os.getenv("KAFKA_CONSUMER_GROUP", "enterprise-memory-ingestion-group")
        self.max_poll_records = int(os.getenv("KAFKA_MAX_POLL_RECORDS", "5"))
        self.session_timeout_ms = int(os.getenv("KAFKA_SESSION_TIMEOUT_MS", "30000"))
        self.max_poll_interval_ms = int(os.getenv("KAFKA_MAX_POLL_INTERVAL_MS", "900000"))

        # Processing configuration
        self.max_retries = 3
        self.retry_delay_base = 2  # seconds (exponential backoff)
        self.running = True

        # Kafka consumer instance
        self.consumer: KafkaConsumer | None = None

        # Dependencies (will be initialized)
        self.minio_adapter = None
        self.repository = None
        self.orchestrator = None
        self.kafka_producer = None

        logger.info(f"Initializing Kafka Consumer Service: {self.consumer_id}")

    async def initialize(self):
        """Initialize all required dependencies and connections"""
        try:
            logger.info(f"Initializing dependencies for {self.consumer_id}...")

            # Import dependencies (lazy loading)
            from src.reinvention_ai_enterprise_memory.core.adapters import (
                get_kafka_producer,
                get_minio_adapter,
            )
            from src.reinvention_ai_enterprise_memory.core.orchestrators.ingestion_orchestrator import (
                get_ingestion_orchestrator,
            )
            from src.reinvention_ai_enterprise_memory.repositories.ingestion_repository import (
                IngestionRepository,
            )

            # Initialize repository
            self.repository = IngestionRepository()
            logger.info("Repository initialized")

            # Initialize orchestrator
            self.orchestrator = get_ingestion_orchestrator()
            logger.info("Orchestrator initialized")

            # Initialize MinIO adapter
            self.minio_adapter = get_minio_adapter()
            logger.info("MinIO adapter initialized")

            # Initialize Kafka producer (for DLQ)
            self.kafka_producer = get_kafka_producer()
            logger.info("Kafka producer initialized")

            # Initialize Kafka consumer
            self.consumer = KafkaConsumer(
                self.topic,
                bootstrap_servers=self.brokers,
                group_id=self.consumer_group,
                auto_offset_reset=os.getenv("KAFKA_AUTO_OFFSET_RESET", "earliest"),
                enable_auto_commit=False,  # Manual commit for reliability
                max_poll_records=self.max_poll_records,
                value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                session_timeout_ms=self.session_timeout_ms,
                max_poll_interval_ms=self.max_poll_interval_ms,
                consumer_timeout_ms=1000,  # 1 second poll timeout for graceful shutdown
            )

            logger.info("Kafka consumer initialized:")
            logger.info(f"   Brokers: {self.brokers}")
            logger.info(f"   Topic: {self.topic}")
            logger.info(f"   Consumer Group: {self.consumer_group}")
            logger.info(f"   Max Poll Records: {self.max_poll_records}")

        except Exception as e:
            logger.error(f"Failed to initialize consumer service: {e}", exc_info=True)
            raise

    async def process_event(self, event: dict[str, Any]) -> bool:
        """
        Process a single ingestion event

        Steps:
        1. Extract event metadata
        2. Download document from MinIO
        3. Parse and chunk document
        4. Generate embeddings via LiteLLM
        5. Store embeddings in Milvus
        6. Store metadata in PostgreSQL
        7. Update status in Redis cache

        Args:
            event: Ingestion event data from Kafka

        Returns:
            bool: True if processed successfully, False otherwise
        """
        ingestion_id = event.get("ingestion_id")
        document_id = event.get("document_id")  # Individual file identifier
        tenant_id = event.get("tenant_id")
        classification_context = event.get("classification_context")
        language = event.get("language")
        minio_path = event.get("minio_path")
        filename = event.get("filename")
        source_id = event.get("source_id")  # Project ID for collection routing
        trace_id = event.get("trace_id")
        transaction_id = event.get("transaction_id")
        file_format = _extract_file_format(filename)
        retry_count = int(event.get("retry_count", 0) or 0)
        failed_step = "validation"

        # Tenant credentials from event (CRITICAL)
        litellm_proxy_url = event.get("litellm_proxy_url")
        litellm_team_id = event.get("litellm_team_id")
        litellm_team_key = event.get("litellm_team_key")
        embedding_model = event.get("embedding_model")
        chunking_strategy = event.get("chunking_strategy", "paragraph")
        
        # Tenant embedding configuration from event
        embedding_batch_size = event.get("embedding_batch_size")
        embedding_max_text_chars = event.get("embedding_max_text_chars")
        embedding_request_connect_timeout = event.get("embedding_request_connect_timeout")
        embedding_request_read_timeout = event.get("embedding_request_read_timeout")
        embedding_request_timeout_retries = event.get("embedding_request_timeout_retries")

        start_time = datetime.utcnow()

        try:
            logger.info(
                f"⚙️ [{self.consumer_id}] Processing: ingestion_id={ingestion_id}, "
                f"document_id={document_id}, file={filename}, tenant={tenant_id}, "
                f"source_id={source_id or 'None (normal flow)'}"
            )
            logger.info(
                f"🔍 [DEBUG] Event IDs - Batch ingestion_id: {ingestion_id}, Document ID: {document_id}"
            )

            # Validate tenant credentials
            failed_step = "tenant_credentials_validation"
            if not all([litellm_proxy_url, litellm_team_id, litellm_team_key]):
                raise ValueError(
                    f"Missing tenant credentials: proxy={bool(litellm_proxy_url)}, "
                    f"team_id={bool(litellm_team_id)}, key={bool(litellm_team_key)}"
                )
            if not embedding_model:
                raise ValueError(
                    "Missing embedding model in ingestion event payload. "
                    "Expected producer to populate DB-backed embedding_model_id."
                )

            # Step 1: Keep status as PENDING while work is in-flight
            failed_step = "status_update_pending"
            await self.repository.update_ingestion_status_simple(
                ingestion_id=ingestion_id,
                document_id=document_id or ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                status="PENDING",
            )
            logger.info("   Status updated: PENDING")

            # Step 2: Download document from MinIO (non-blocking)
            failed_step = "minio_download"
            logger.info(f"   Downloading from MinIO: {minio_path}")
            bucket = os.getenv("MINIO_BUCKET_DOCUMENTS", "enterprise-memory-documents")
            file_stream = await asyncio.to_thread(
                self.minio_adapter.download_document, bucket, minio_path
            )

            if not file_stream:
                raise Exception(f"Failed to download document from MinIO: {minio_path}")

            file_content = await asyncio.to_thread(file_stream.read)
            logger.info(f"   Downloaded: {len(file_content)} bytes")

            # Step 3: Parse and chunk document using ETL processor (non-blocking)
            failed_step = "document_parsing"
            logger.info(f"Processing document with strategy: {chunking_strategy}")

            from src.reinvention_ai_enterprise_memory.core.processors import ETLProcessor

            etl_processor = ETLProcessor()
            try:
                chunks = await asyncio.to_thread(
                    etl_processor.process_document,
                    file_content=file_content,
                    filename=filename,
                    chunking_strategy=chunking_strategy,
                )
            except Exception as parsing_error:
# [DRY-RUN]                 await emit_document_parsing_failed_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     ingestion_id=ingestion_id,
# [DRY-RUN]                     filename=filename or "unknown",
# [DRY-RUN]                     file_format=file_format,
# [DRY-RUN]                     error=f"{type(parsing_error).__name__}: {parsing_error}",
# [DRY-RUN]                 )
                with _tracer.start_as_current_span("ingestion.parsing_failed") as _span:
                    _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                    _span.set_attribute("ingestion.parse.filename", filename or "unknown")
                    _span.set_attribute("ingestion.parse.file_format", file_format)
                    _span.set_attribute("ingestion.parse.error", f"{type(parsing_error).__name__}: {parsing_error}"[:500])
                raise

            extracted_char_count = sum(len(str(chunk.get("chunk_text", ""))) for chunk in chunks)
            page_numbers = {
                chunk.get("page_number")
                for chunk in chunks
                if chunk.get("page_number") is not None
            }
            page_count = len(page_numbers) if page_numbers else 0

# [DRY-RUN]             await emit_document_parsing_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 ingestion_id=ingestion_id,
# [DRY-RUN]                 file_format=file_format,
# [DRY-RUN]                 page_count=page_count,
# [DRY-RUN]                 char_count=extracted_char_count,
# [DRY-RUN]             )
            with _tracer.start_as_current_span("ingestion.parsing_completed") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                _span.set_attribute("ingestion.parse.file_format", file_format)
                _span.set_attribute("ingestion.parse.page_count", page_count)
                _span.set_attribute("ingestion.parse.char_count", extracted_char_count)

            if not chunks:
                logger.warning(f"   No chunks extracted from {filename}")
                await self.repository.update_ingestion_status_simple(
                    ingestion_id=ingestion_id,
                    document_id=document_id or ingestion_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    status="COMPLETED",
                    chunks_count=0,
                    vectors_count=0,
                )
                return True

            logger.info(f"   Created {len(chunks)} chunks")

# [DRY-RUN]             await emit_chunking_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 ingestion_id=ingestion_id,
# [DRY-RUN]                 chunking_strategy=chunking_strategy,
# [DRY-RUN]                 chunk_count=len(chunks),
# [DRY-RUN]             )
            with _tracer.start_as_current_span("ingestion.chunking_completed") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                _span.set_attribute("ingestion.chunking.strategy", chunking_strategy or "")
                _span.set_attribute("ingestion.chunking.chunk_count", len(chunks))

            # Step 4: Generate embeddings using tenant credentials (CRITICAL FIX)
            failed_step = "embedding_generation"
            logger.info(f"   Generating embeddings with model: {embedding_model}")
            logger.info(f"   Using team credentials - team_id: {litellm_team_id}")

            project_embedding_dimension: int | None = None
            if source_id and (classification_context or "").lower() == "sop":
                from src.reinvention_ai_enterprise_memory.repositories.project_repository import (
                    ProjectRepository,
                )

                project_repo = ProjectRepository()
                try:
                    project_embedding_dimension = project_repo.get_embedding_dimension_by_project_id(
                        project_id=source_id,
                        tenant_id=tenant_id,
                        classification_context=classification_context,
                        language=language,
                    )
                finally:
                    project_repo.close()

                if project_embedding_dimension is None:
                    raise ValueError(
                        f"Project embedding dimension not found for source_id={source_id}, "
                        f"tenant_id={tenant_id}, context={classification_context}, language={language}"
                    )

                logger.info(
                    "   Project flow embedding dimension resolved from project table: %s",
                    project_embedding_dimension,
                )
            elif source_id:
                logger.info(
                    "   Non-SOP project flow: using env-based embedding dimension (context=%s)",
                    classification_context,
                )

            from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

            embedding_service = LiteLLMEmbeddingService(
                proxy_url=litellm_proxy_url,
                api_key=litellm_team_key,  # Team-specific key (mandatory)
                model=embedding_model,
                team_id=litellm_team_id,  # Team isolation
                embedding_dimensions=project_embedding_dimension,
                embedding_batch_size=embedding_batch_size,
                embedding_max_text_chars=embedding_max_text_chars,
                embedding_request_connect_timeout=embedding_request_connect_timeout,
                embedding_request_read_timeout=embedding_request_read_timeout,
                embedding_request_timeout_retries=embedding_request_timeout_retries,
            )

            chunk_texts = [chunk["chunk_text"] for chunk in chunks]
            embedding_start = time.perf_counter()
            try:
                embeddings = await asyncio.to_thread(
                    embedding_service.generate_embeddings,
                    texts=chunk_texts
                )
            except Exception as embedding_error:
# [DRY-RUN]                 await emit_embedding_failed_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     ingestion_id=ingestion_id,
# [DRY-RUN]                     embedding_model=embedding_model,
# [DRY-RUN]                     error=f"{type(embedding_error).__name__}: {embedding_error}",
# [DRY-RUN]                 )
                with _tracer.start_as_current_span("ingestion.embedding_failed") as _span:
                    _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                    _span.set_attribute("ingestion.embedding.model", embedding_model or "")
                    _span.set_attribute("ingestion.embedding.error", f"{type(embedding_error).__name__}: {embedding_error}"[:500])
                raise

            embedding_latency_ms = int((time.perf_counter() - embedding_start) * 1000)

            if not embeddings or len(embeddings) != len(chunks):
# [DRY-RUN]                 await emit_embedding_failed_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     ingestion_id=ingestion_id,
# [DRY-RUN]                     embedding_model=embedding_model,
# [DRY-RUN]                     error=(
# [DRY-RUN]                         f"Embedding generation failed: expected {len(chunks)} "
# [DRY-RUN]                         f"but got {len(embeddings) if embeddings else 0}"
# [DRY-RUN]                     ),
# [DRY-RUN]                 )
                _count_got = len(embeddings) if embeddings else 0
                with _tracer.start_as_current_span("ingestion.embedding_failed") as _span:
                    _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                    _span.set_attribute("ingestion.embedding.model", embedding_model or "")
                    _span.set_attribute("ingestion.embedding.error", f"count mismatch: expected {len(chunks)}, got {_count_got}")
                raise Exception(
                    f"Embedding generation failed: expected {len(chunks)} but got {len(embeddings) if embeddings else 0}"
                )

            logger.info(f"   Generated {len(embeddings)} embeddings")

# [DRY-RUN]             await emit_embedding_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 ingestion_id=ingestion_id,
# [DRY-RUN]                 chunk_count=len(chunks),
# [DRY-RUN]                 embedding_model=embedding_model,
# [DRY-RUN]                 latency_ms=embedding_latency_ms,
# [DRY-RUN]             )
            with _tracer.start_as_current_span("ingestion.embedding_completed") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                _span.set_attribute("ingestion.embedding.model", embedding_model or "")
                _span.set_attribute("ingestion.embedding.chunk_count", len(chunks))
                _span.set_attribute("ingestion.embedding.latency_ms", embedding_latency_ms)

            embedding_usage = getattr(embedding_service, "last_embedding_usage", None) or {}
# [DRY-RUN]             await emit_embedding_token_usage_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 llm_model=embedding_model,
# [DRY-RUN]                 prompt_tokens=int(embedding_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]                 completion_tokens=int(embedding_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]                 total_tokens=int(embedding_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]                 total_token_cost=str(float(embedding_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]                 latency_ms=embedding_latency_ms,
# [DRY-RUN]                 purpose="ingestion_embedding",
# [DRY-RUN]                 user_id="system",
# [DRY-RUN]             )
            with _tracer.start_as_current_span("ingestion.embedding_token_usage") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                _span.set_attribute("ingestion.llm.model", embedding_model or "")
                _span.set_attribute("ingestion.llm.prompt_tokens", int(embedding_usage.get("prompt_tokens", 0) or 0))
                _span.set_attribute("ingestion.llm.completion_tokens", int(embedding_usage.get("completion_tokens", 0) or 0))
                _span.set_attribute("ingestion.llm.total_tokens", int(embedding_usage.get("total_tokens", 0) or 0))
                _span.set_attribute("ingestion.llm.total_token_cost", str(float(embedding_usage.get("total_cost_usd", 0.0) or 0.0)))
                _span.set_attribute("ingestion.llm.purpose", "ingestion_embedding")
            em_otel.record_token_usage(
                purpose="ingestion_embedding",
                model=embedding_model or "",
                prompt_tokens=int(embedding_usage.get("prompt_tokens", 0) or 0),
                completion_tokens=int(embedding_usage.get("completion_tokens", 0) or 0),
                total_tokens=int(embedding_usage.get("total_tokens", 0) or 0),
                cost_usd=float(embedding_usage.get("total_cost_usd", 0.0) or 0.0),
                latency_ms=embedding_latency_ms,
                tenant_id=tenant_id,
                user_id="system",
            )

            # Step 5: Attach embeddings to chunks and add metadata
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                chunk["chunk_embedding"] = embedding
                chunk["topic_id"] = 0

            # Step 6: Store embeddings in Milvus (CRITICAL FIX - actually store!)
            failed_step = "vector_store_write"
            logger.info(f"   Storing {len(chunks)} chunks with embeddings in Milvus...")

            from src.reinvention_ai_enterprise_memory.core.vectorstores import VectorStoreFactory

            vector_store = VectorStoreFactory.create_adapter("milvus")

            # Generate ingested_chunks_id using document_id if available (for batch uploads)
            # or ingestion_id (for single file uploads)
            chunk_identifier = document_id if document_id else ingestion_id
            ingested_chunks_id = f"{chunk_identifier}_chunks"
            # Preserve the ingestion-driven version computed during record preparation.
            version = int(event.get("version", 0) or 0)

            logger.info(
                f"   [DEBUG] Before store_embeddings - document_id={document_id}, ingestion_id={ingestion_id}"
            )

            store_success = vector_store.store_embeddings(
                ingested_chunks_id=ingested_chunks_id,
                chunks=chunks,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                file_name=filename,
                version=version,
                document_id=document_id,  # Individual document ID
                ingestion_id=ingestion_id,  # Batch/upload level ingestion ID
                source_id=source_id,  # Pass source_id for collection routing (project flow)
            )

            if not store_success:
                raise Exception("Failed to store embeddings in Milvus")

            logger.info(f"   Successfully stored {len(chunks)} chunks in Milvus")

            # Step 7: Update status to COMPLETED
            # Use document_id if available (batch), otherwise ingestion_id (single file)
            failed_step = "status_update_completed"
            status_id = document_id if document_id else ingestion_id

            await self.repository.update_ingestion_status_simple(
                ingestion_id=ingestion_id,
                document_id=status_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                status="COMPLETED",
                chunks_count=len(chunks),
                vectors_count=len(embeddings),
            )

            # Step 8: Invalidate cache if this was an amendment (document_id present)
            # Strategy: Invalidate entire batch cache when any document in the batch is amended
            if document_id:  # Amendment detected
                try:
                    from src.reinvention_ai_enterprise_memory.services.redis_cache_service import (
                        get_redis_cache_service,
                    )
                    
                    cache_service = get_redis_cache_service()
                    
                    # Invalidate all cache entries for this ingestion_id (batch-level invalidation)
                    # When one document in a batch is amended, we invalidate all caches for that batch
                    # because cached results may contain chunks from multiple documents
                    # Pattern must skip: retrieval_method (*), top_k (*), query_hash (*)
                    # to correctly match position 8-9 where ing:{ingestion_id} is located
                    # Cache key structure:
                    # em:cache:{tenant}:{classification}:{language}:{retrieval_method}:{top_k}:{query_hash}:ing:{ingestion_id}:*
                    # Position:  0     1      2          3              4                 5         6       7      8    9           10+
                    invalidation_pattern = f"em:cache:{tenant_id}:{classification_context}:{language}:*:*:*:ing:{ingestion_id}:*"
                    
                    deleted_count = cache_service.delete_by_pattern(invalidation_pattern)
                    
                    if deleted_count > 0:
                        logger.info(
                            f"Cache invalidated for ingestion batch: {ingestion_id} "
                            f"(amended document: {document_id}, {deleted_count} cache entries cleared)"
                        )
                    else:
                        logger.debug(f"No cache entries found for ingestion_id: {ingestion_id}")
                        
                except Exception as cache_error:
                    # Cache invalidation failure should not fail the ingestion
                    logger.warning(
                        f"Cache invalidation failed for ingestion {ingestion_id} (non-critical): {cache_error}"
                    )

            processing_time = (datetime.utcnow() - start_time).total_seconds()
            total_latency_ms = int(processing_time * 1000)

            with _tracer.start_as_current_span("ingestion.document_completed") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "")
                _span.set_attribute("ingestion.chunk_count", len(chunks))
                _span.set_attribute("ingestion.total_latency_ms", total_latency_ms)
                _span.set_attribute("ingestion.classification_context", classification_context or "")
                _span.set_attribute("ingestion.language", language or "")

# [DRY-RUN]             await emit_ingestion_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 ingestion_id=ingestion_id,
# [DRY-RUN]                 chunk_count=len(chunks),
# [DRY-RUN]                 total_latency_ms=total_latency_ms,
# [DRY-RUN]                 classification_context=classification_context,
# [DRY-RUN]                 language=language,
# [DRY-RUN]             )

            logger.info(
                f"   [{self.consumer_id}] Completed: {ingestion_id} "
                f"({processing_time:.2f}s, {len(chunks)} chunks, {len(embeddings)} vectors STORED IN MILVUS)"
            )
            return True

        except Exception as e:
            logger.error(
                f"[{self.consumer_id}] Error processing {ingestion_id}: {e}", exc_info=True
            )
            event["last_error"] = f"{type(e).__name__}: {e}"

            with _tracer.start_as_current_span("ingestion.document_failed") as _span:
                _span.set_attribute("ingestion.ingestion_id", ingestion_id or "unknown")
                _span.set_attribute("ingestion.failed_step", failed_step)
                _span.set_attribute("ingestion.error", str(e)[:500])

# [DRY-RUN]             await emit_ingestion_failed_event(
# [DRY-RUN]                 tenant_id=tenant_id or "unknown-tenant",
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 ingestion_id=ingestion_id or "unknown-ingestion",
# [DRY-RUN]                 failed_step=failed_step,
# [DRY-RUN]                 error=event["last_error"],
# [DRY-RUN]                 retry_count=retry_count,
# [DRY-RUN]             )

            # Update status to FAILED
            try:
                await self.repository.update_ingestion_status_simple(
                    ingestion_id=ingestion_id,
                    document_id=document_id or ingestion_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    status="FAILED",
                    error_message=str(e),
                )
            except Exception as status_error:
                logger.error(f"Failed to update failure status: {status_error}")

            return False

    async def process_with_retry(
        self,
        event: dict[str, Any],
        *,
        topic: str | None = None,
        partition: int | None = None,
        offset: int | None = None,
    ) -> bool:
        """
        Process event with retry logic and DLQ routing

        Args:
            event: Event data (must contain retry_count field)

        Returns:
            bool: True if successful, False if failed after retries
        """
        ingestion_id = event.get("ingestion_id")
        try:
            retry_count = int(event.get("retry_count") or 0)
        except (TypeError, ValueError):
            retry_count = 0
        jwt_ctx_token = set_event_jwt_token(event.get("jwt_token"))

        try:
            try:
# [DRY-RUN]                 await emit_kafka_event_consumed_event(
# [DRY-RUN]                     tenant_id=event.get("tenant_id") or "unknown-tenant",
# [DRY-RUN]                     trace_id=event.get("trace_id"),
# [DRY-RUN]                     transaction_id=event.get("transaction_id"),
# [DRY-RUN]                     ingestion_id=ingestion_id or "unknown-ingestion",
# [DRY-RUN]                     kafka_topic=topic or self.topic,
# [DRY-RUN]                     consumer_group=self.consumer_group,
# [DRY-RUN]                     retry_count=retry_count,
# [DRY-RUN]                     partition=partition,
# [DRY-RUN]                     offset=offset,
# [DRY-RUN]                 )
                with _tracer.start_as_current_span("ingestion.kafka_event_consumed") as _span:
                    _span.set_attribute("ingestion.ingestion_id", ingestion_id or "unknown")
                    _span.set_attribute("ingestion.kafka.topic", topic or self.topic)
                    _span.set_attribute("ingestion.kafka.consumer_group", self.consumer_group)
                    _span.set_attribute("ingestion.kafka.retry_count", retry_count)
                    if partition is not None:
                        _span.set_attribute("ingestion.kafka.partition", partition)
                    if offset is not None:
                        _span.set_attribute("ingestion.kafka.offset", offset)
            except Exception as emit_error:
                logger.warning(
                    "Failed to emit memory.ingestion.kafka.event.consumed for ingestion_id=%s: %s",
                    ingestion_id,
                    emit_error,
                )

            # Process event
            success = await self.process_event(event)

            if success:
                return True

            # Failed - check if should retry
            if retry_count < self.max_retries:
                # Increment retry count for next attempt
                event["retry_count"] = retry_count + 1

                # Apply exponential backoff before retrying to avoid hot-looping
                backoff_delay = min(2 ** retry_count, 60)
                logger.warning(
                    f"[{self.consumer_id}] Will retry {ingestion_id} "
                    f"(attempt {retry_count + 1}/{self.max_retries}) "
                    f"after {backoff_delay} seconds"
                )
                await asyncio.sleep(backoff_delay)

                # Republish event with updated retry count to Kafka
                try:
                    self.kafka_producer._producer.send(
                        self.kafka_producer.topic,
                        key=event.get("tenant_id"),
                        value=event
                    )
                    logger.info(
                        f"[{self.consumer_id}] Republished {ingestion_id} with retry_count={event['retry_count']}"
                    )
                    # Return True to mark this event as "handled" and commit offset
                    # This prevents re-polling the original event on consumer restart
                    # The retry will happen via the republished event
                    return True
                except Exception as republish_error:
                    logger.error(f"Failed to republish event for retry: {republish_error}")
                    # Republish failed - return False so offset is not committed
                    # and event will be retried on restart
                    return False
            # Max retries exceeded - move to DLQ
            logger.error(
                f"[{self.consumer_id}] Max retries exceeded for {ingestion_id}. Moving to DLQ."
            )

            # Include final retry count in DLQ event
            event["retry_count"] = retry_count
            event["final_retry_count"] = retry_count

            # Publish to DLQ
            try:
                self.kafka_producer.publish_to_dlq(
                    event=event,
                    error_message=f"Failed after {retry_count} retries (max: {self.max_retries})"
                )

# [DRY-RUN]                 await emit_ingestion_dlq_routed_event(
# [DRY-RUN]                     tenant_id=event.get("tenant_id") or "unknown-tenant",
# [DRY-RUN]                     trace_id=event.get("trace_id"),
# [DRY-RUN]                     transaction_id=event.get("transaction_id"),
# [DRY-RUN]                     ingestion_id=ingestion_id or "unknown-ingestion",
# [DRY-RUN]                     retry_count=int(retry_count),
# [DRY-RUN]                     max_retries=int(self.max_retries),
# [DRY-RUN]                     dlq_topic=self.dlq_topic,
# [DRY-RUN]                     last_error=str(
# [DRY-RUN]                         event.get("last_error")
# [DRY-RUN]                         or f"Failed after {retry_count} retries (max: {self.max_retries})"
# [DRY-RUN]                     ),
# [DRY-RUN]                 )
                with _tracer.start_as_current_span("ingestion.dlq_routed") as _span:
                    _span.set_attribute("ingestion.ingestion_id", ingestion_id or "unknown")
                    _span.set_attribute("ingestion.dlq.topic", self.dlq_topic)
                    _span.set_attribute("ingestion.dlq.retry_count", int(retry_count))
                    _span.set_attribute("ingestion.dlq.max_retries", int(self.max_retries))
                    _span.set_attribute("ingestion.dlq.last_error", str(event.get("last_error") or f"Failed after {retry_count} retries")[:500])

                # Return True to mark as "handled" and commit offset
                # Event is now in DLQ and should not be re-polled
                return True
            except Exception as dlq_error:
                logger.error(f"   CRITICAL: Failed to publish to DLQ: {dlq_error}")
                # DLQ publish failed - return False so offset is not committed
                # and event will be retried on restart
                return False
        finally:
            reset_event_jwt_token(jwt_ctx_token)

    async def run(self):
        """Main consumer loop"""
        try:
            # Initialize dependencies
            await self.initialize()

            # Setup signal handlers for graceful shutdown
            signal.signal(signal.SIGINT, self._handle_shutdown)
            signal.signal(signal.SIGTERM, self._handle_shutdown)

            logger.info(f"[{self.consumer_id}] Started. Waiting for events...")

            while self.running:
                try:
                    # Poll for messages
                    message_batch = self.consumer.poll(
                        timeout_ms=1000, max_records=self.max_poll_records
                    )

                    if not message_batch:
                        await asyncio.sleep(0.1)  # Prevent busy waiting
                        continue

                    # Process messages concurrently
                    tasks = []
                    for topic_partition, messages in message_batch.items():
                        logger.info(
                            f"📨 [{self.consumer_id}] Received {len(messages)} messages from "
                            f"partition {topic_partition.partition}"
                        )

                        for message in messages:
                            event = message.value
                            task = asyncio.create_task(
                                self.process_with_retry(
                                    event,
                                    topic=topic_partition.topic,
                                    partition=topic_partition.partition,
                                    offset=message.offset,
                                )
                            )
                            tasks.append((task, event.get("ingestion_id")))

                    # Wait for all tasks to complete
                    if tasks:
                        results = await asyncio.gather(
                            *[t[0] for t in tasks], return_exceptions=True
                        )

                        # Log results
                        successful = sum(1 for r in results if r is True)
                        failed = len(results) - successful
                        logger.info(
                            f"[{self.consumer_id}] Batch processed: "
                            f"{successful} successful, {failed} failed"
                        )

                        # Commit offsets when all messages are successfully handled
                        # Messages are considered "handled" if they:
                        # 1. Completed successfully, OR
                        # 2. Were republished for retry, OR
                        # 3. Were sent to DLQ after max retries
                        # Only messages that fail to republish/DLQ will be re-polled on restart
                        if failed == 0 and successful > 0:
                            self.consumer.commit()
                            logger.info(f"[{self.consumer_id}] Offsets committed for {successful} handled messages")
                        elif failed > 0:
                            logger.warning(
                                f"[{self.consumer_id}] Not committing offsets - {failed} messages failed to handle. "
                                f"Failed messages will be re-polled after consumer restart."
                            )

                except KafkaError as e:
                    logger.error(f"Kafka error: {e}")
                    await asyncio.sleep(5)  # Wait before retrying
                except Exception as e:
                    logger.error(f"Unexpected error in consumer loop: {e}", exc_info=True)
                    await asyncio.sleep(5)

        except KeyboardInterrupt:
            logger.info(f"[{self.consumer_id}] Received interrupt signal")
        finally:
            await self.shutdown()

    def _handle_shutdown(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"[{self.consumer_id}] Received signal {signum}, shutting down...")
        self.running = False

    async def shutdown(self):
        """Graceful shutdown"""
        logger.info(f"[{self.consumer_id}] Shutting down...")

        if self.consumer:
            try:
                self.consumer.close()
                logger.info("   Kafka consumer closed")
            except Exception as e:
                logger.error(f"   Error closing consumer: {e}")

        if self.repository:
            try:
                self.repository.close()
                logger.info("Repository closed")
            except Exception as e:
                logger.error(f"Error closing repository: {e}")

        logger.info(f"[{self.consumer_id}] Shutdown complete")


async def main():
    """Main entry point"""
    # Configure logging
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
    )

    service = KafkaConsumerService()
    await service.run()


if __name__ == "__main__":
    asyncio.run(main())
