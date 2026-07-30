"""
Enterprise Memory ETL System - Main FastAPI Application
Production-grade ETL system with multi-tenancy support
"""

import hashlib
import json
import logging
import os
import time
import uuid
from typing import Any, Optional
from datetime import datetime
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.core.processors import (
    LiteLLMEmbeddingService,
)
from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_bm25_search import (
    MilvusBM25SearchAdapter,
)
from src.reinvention_ai_enterprise_memory.models.ingestion import (
    DocumentInfo,
    IngestionResponse,
    IngestionStatus,
    calculate_batch_status,
)
from src.reinvention_ai_enterprise_memory.models.project import (
    PROJECT_INIT_RESPONSES,
    ProjectInitRequest,
    ProjectInitResponse,
)
from src.reinvention_ai_enterprise_memory.models.retrieval import (
    RetrievalRequest,
    RetrievalResponse,
)
from src.reinvention_ai_enterprise_memory.services.arc.pipeline import run_arc_pipeline
from src.reinvention_ai_enterprise_memory.services.arc.relevance_classifier_service import RelevanceClassifierService
from src.reinvention_ai_enterprise_memory.services.batch_ingestion_service import (
    BatchIngestionService,
)
from src.reinvention_ai_enterprise_memory.services.ingestion_service import IngestionService
from src.reinvention_ai_enterprise_memory.utils.zip_ingestion import ZipIngestion
from src.reinvention_ai_enterprise_memory.utils import em_otel
from src.reinvention_ai_enterprise_memory.services.llm_answer_service import LLMAnswerService
from src.reinvention_ai_enterprise_memory.services.llm_rerank_service import LLMRerankService
from src.reinvention_ai_enterprise_memory.services.method_one_selection_service import MethodOneSASelectionService
from src.reinvention_ai_enterprise_memory.utils.method_one_summaries import get_sa_plan
from src.reinvention_ai_enterprise_memory.services.project_service import (
    ProjectInitRollbackError,
    ProjectInitRuntimeRollbackError,
    ProjectService,
)
from src.reinvention_ai_enterprise_memory.services.redis_cache_service import get_redis_cache_service
from src.reinvention_ai_enterprise_memory.repositories.ingestion_repository import IngestionRepository
from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult
from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import (
    build_chunk_result,
    normalize_multiple_of_five,
    resolve_collection_name,
    safe_int_env,
)
from src.reinvention_ai_enterprise_memory.utils.validation_dependencies import (
    create_validation_context,
    validate_ingestion_headers,
    validate_retrieval_headers,
)
from src.reinvention_ai_enterprise_memory.utils.validator import InputValidator
from src.reinvention_ai_enterprise_memory.utils.query_normalizer import QueryNormalizer
from src.reinvention_ai_enterprise_memory.utils.event_emitters import (
    emit_arc_companion_loaded_event,
    emit_arc_companion_summarized_event,
    emit_arc_entity_identified_event,
    emit_arc_entity_selected_event,
    emit_arc_entity_selector_token_usage_event,
    emit_arc_query_optimized_event,
    emit_arc_query_optimizer_token_usage_event,
    emit_arc_result_packaged_event,
    emit_arc_vector_retrieved_event,
    emit_ingestion_custom_event,
    emit_llm_answer_token_usage_event,
    emit_llm_rerank_token_usage_event,
    emit_method_one_sa_token_usage_event,
    emit_retrieval_cache_hit_event,
    emit_retrieval_completed_event,
    emit_retrieval_cache_miss_event,
    emit_retrieval_deduplication_completed_event,
    emit_retrieval_failed_event,
    emit_retrieval_llm_summary_generated_event,
    emit_retrieval_reranking_executed_event,
    emit_retrieval_vector_search_executed_event,
    emit_retrieval_result_cached_event,
    emit_tenant_config_not_found_event,
)
from src.reinvention_ai_enterprise_memory.utils.cache_metrics import (
    get_cache_metrics_tracker,
    CacheTimer,
)
from src.reinvention_ai_enterprise_memory.utils.deduplication import HybridDeduplicator
from src.reinvention_ai_enterprise_memory.core.auth import TokenClaims, get_token_claims
from src.reinvention_ai_auth_shim.fastapi_adapter import AuthShimMiddleware
from opentelemetry import trace as otel_trace
from src.reinvention_ai_enterprise_memory.middleware.logging_middleware import (
    ProjectManagementEventLoggingMiddleware,
    MethodOneEventLoggingMiddleware,
    RequestResponseLoggingMiddleware,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Enterprise Memory ETL System",
    description="Production-grade ETL system for document ingestion with dynamic multi-tenancy support",
    version="2.0.0",
    root_path=os.getenv("ROOT_PATH", ""),
)
# Add SHIM middleware first so CORS remains outermost and can decorate
# early 401/403 responses with CORS headers.
app.add_middleware(AuthShimMiddleware)
# Add CORS middleware to allow frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (can be restricted to specific domains in production)
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods
    allow_headers=["*"],  # Allow all headers
)

# Add request/response logging middleware
# Logs trace_id, product_caller (x-productCaller), and transaction_id (x-transactionId) for all requests
app.add_middleware(
    RequestResponseLoggingMiddleware,
    skip_paths={"/"},  # Skip health check endpoint to reduce noise
)
app.add_middleware(ProjectManagementEventLoggingMiddleware)
app.add_middleware(MethodOneEventLoggingMiddleware)

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize resources on startup"""
    logger.info("Starting Enterprise Memory ETL System...")
    logger.info("Connecting to RDS PostgreSQL...")

    # Create tables if they don't exist
    try:
        from src.reinvention_ai_enterprise_memory.config.database import Base, engine

        Base.metadata.create_all(bind=engine)
        logger.info("✓ Database tables initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database tables: {e}")
        raise

    # Validate critical environment variables early
    minio_bucket_documents = os.getenv("MINIO_BUCKET_DOCUMENTS")
    if not minio_bucket_documents:
        logger.error(
            "MINIO_BUCKET_DOCUMENTS environment variable is not set; MinIO uploads will fail"
        )
        raise RuntimeError(
            "MINIO_BUCKET_DOCUMENTS environment variable is required for file storage operations"
        )


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "service": "Enterprise Memory ETL System",
        "status": "healthy",
        "version": "2.0.0",
        "architecture": "Dynamic Table Naming per Tenant/Context/Language",
        "database": "AWS RDS PostgreSQL (Manual Table Management)",
    }


def _touch_ingestion_versions_task(
    tenant_id: str,
    classification_context: str,
    language: str,
    ingestion_version_pairs: list[tuple[str, int | None]],
) -> None:
    """Background task: update last_accessed_at for retrieved ingestion/version pairs."""
    if not ingestion_version_pairs:
        return

    repo = IngestionRepository()
    try:
        repo.touch_ingestion_versions(
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            ingestion_version_pairs=ingestion_version_pairs,
        )
    except Exception as e:
        logger.warning(
            "Failed background touch for retrieval activity timestamps: %s",
            e,
            exc_info=True,
        )
    finally:
        repo.close()


def _validate_no_duplicate_document_ids(document_ids: list[str], source_field: str) -> None:
    """Reject duplicate document_ids within the same ingestion request."""
    normalized_ids = [doc_id.strip().lower() for doc_id in document_ids if doc_id]
    seen: set[str] = set()
    duplicates: set[str] = set()

    for doc_id in normalized_ids:
        if doc_id in seen:
            duplicates.add(doc_id)
        seen.add(doc_id)

    if duplicates:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Duplicate document_id values are not allowed in the same ingestion request "
                f"for '{source_field}': {sorted(duplicates)}"
            ),
        )


async def _emit_tenant_config_not_found_event(
    *,
    tenant_id: str,
    classification_context: str,
    language: str,
    trace_id: str,
    transaction_id: str | None = None,
) -> None:
    """Emit tenant-config-not-found event without impacting API flow."""
# [DRY-RUN]     await emit_tenant_config_not_found_event(
# [DRY-RUN]         tenant_id=tenant_id,
# [DRY-RUN]         classification_context=classification_context,
# [DRY-RUN]         language=language,
# [DRY-RUN]         trace_id=trace_id,
# [DRY-RUN]         transaction_id=transaction_id,
# [DRY-RUN]     )


def _normalize_rejection_reason(rejected: dict) -> str:
    """Map rejection text into stable reason codes for event payloads."""
    reason = str(rejected.get("reason", "")).lower()
    if rejected.get("source_zip"):
        return "zip_issue"
    if "exceeds" in reason and "size" in reason:
        return "size_exceeded"
    if "file type" in reason or "extension" in reason or "format" in reason:
        return "unsupported_file_format"
    return "validation_rejected"


async def _emit_ingestion_event(
    *,
    event_type: str,
    tenant_id: str,
    trace_id: str,
    transaction_id: str | None,
    status: str,
    payload: dict,
) -> None:
    """Emit ingestion events using shared reusable event emitter helpers."""
# [DRY-RUN]     await emit_ingestion_custom_event(
# [DRY-RUN]         event_type=event_type,
# [DRY-RUN]         tenant_id=tenant_id,
# [DRY-RUN]         trace_id=trace_id,
# [DRY-RUN]         transaction_id=transaction_id,
# [DRY-RUN]         status=status,
# [DRY-RUN]         payload=payload,
# [DRY-RUN]         actor_type="user",
# [DRY-RUN]     )


@app.post("/v1/ingestions", response_model=IngestionResponse)
async def create_ingestion(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(
        ..., description="Document file(s) to ingest - single or multiple"
    ),
    headers: dict = Depends(validate_ingestion_headers),
    authorization: TokenClaims = Depends(get_token_claims),
    ingestion_id: str | None = Form(
        None,
        description="Ingestion ID for batch tracking - auto-generated if not provided",
    ),
    document_id: str | None = Form(
        None,
        description="[LEGACY] Comma-separated document ID(s) for amendments. Use document_mapping for explicit filename-to-ID mapping.",
    ),
    document_list: str | None = Form(
        None,
        description='JSON array mapping filenames to document IDs: [{"filename": "file.pdf", "document_id": "uuid"}, ...]. Null document_id means new document.',
    ),
    source_id: str | None = Form(None, description="Source/use case identifier (optional)"),
    batch_mode: bool | None = Form(False, description="Whether this is a batch ingestion"),
):
    """
    Unified document ingestion endpoint with Kafka-based asynchronous processing

    **Processing Mode:**
    - **All files (single or multiple)**: Asynchronous Kafka-based processing
      - Upload documents to MinIO
      - Publish events to Kafka (3 partitions, distributed by tenant_id)
      - Return batch_id immediately with PENDING status
      - Background consumers (3 instances) process documents concurrently:
        * Download from MinIO
        * Parse and chunk document
        * Generate embeddings (LiteLLM with team isolation)
        * Store in Milvus vector database
        * Update status to COMPLETED in PostgreSQL

    **Benefits:**
    - Non-blocking API response (<1 second)
    - Parallel processing via 3 Kafka consumers
    - Horizontal scalability (add more partitions/consumers)
    - Fault tolerance (at-least-once delivery with Redis idempotency)
    - Consistent processing path for all uploads

    **Versioning & Amendment Flow:**
    - **New Documents (no document_id):** Each file gets a unique document_id (version 0)
    - **Amendments - Option 1 (Recommended): JSON Mapping**
      - Provide document_mapping with explicit filename-to-ID mapping
      - Example: document_mapping='[{"filename":"contract.pdf","document_id":"uuid-1"},{"filename":"new.pdf","document_id":null}]'
      - Eliminates position-based ambiguity, safer for bulk amendments
    - **Amendments - Option 2 (Legacy): Position-Based**
      - Provide comma-separated document_id matching file order
      - Example: files=[file1.pdf, file2.pdf], document_id="uuid-1,uuid-2"
      - Files must be in exact order matching document IDs
    - System marks old chunks as non-latest and creates new versions
    - Retrieval automatically returns only latest version

    Args:
        files: Document file(s) to ingest (multipart/form-data)
        tenant_id: Tenant identifier (header, e.g., EMtenant1)
        classification_context: Classification context (header, e.g., SOP)
        language: Language code (header, e.g., EN)
        ingestion_id: Batch-level tracking ID (auto-generated if not provided)
        document_id: [LEGACY] Comma-separated document ID(s) for amendments (optional)
        document_mapping: JSON array with explicit filename-to-document_id mapping (recommended)
        source_id: Optional source/use case identifier (form field)
        batch_mode: Deprecated - all uploads use batch mode (optional)

    Returns:
        IngestionResponse: Response with batch_id and document statuses
            - status: PENDING (processing happens asynchronously)
            - documents[]: List of uploaded files with initial metadata
            - Total count of successful/failed uploads to MinIO
    """
    try:
        tenant_config_not_found_emitted = False
        tenant_id = headers["tenant_id"]
        classification_context = headers["classification_context"]
        language = headers["language"]
        trace_id = headers.get("trace_id") or str(uuid.uuid4())
        product_caller = headers.get("product_caller")
        transaction_id = headers.get("transaction_id")

        original_file_count = len(files or [])
        await _emit_ingestion_event(
            event_type="memory.ingestion.request.received",
            tenant_id=tenant_id,
            trace_id=trace_id,
            transaction_id=transaction_id,
            status="success",
            payload={
                "description": "Document upload request received at ingestion endpoint",
                "severity": "info",
                "classification_context": classification_context,
                "language": language,
                "file_count": original_file_count,
                "transaction_id": transaction_id,
                "product_caller": product_caller,
            },
        )

        if ingestion_id:
            ingestion_id = InputValidator.validate_ingestion_id(ingestion_id)

        if not files or len(files) == 0:
            raise HTTPException(status_code=400, detail="At least one file is required")

        # === CHEAP REQUEST-SHAPE VALIDATIONS (fail-fast before expensive ZIP expansion) ===

        # Validate: document_id and document_mapping are mutually exclusive
        if document_id and document_list:
            raise HTTPException(
                status_code=400,
                detail="Cannot provide both 'document_id' and 'document_list'. Use document_list (recommended) or document_id (legacy)."
            )

        # Validate source_id format early if provided
        if source_id:
            source_id = InputValidator.validate_source_id(source_id)

        # Parse and validate document_list JSON structure (without filename matching - that requires actual file list)
        mapping_dict_for_validation = None
        document_id_list_for_validation = None

        if document_list:
            try:
                mappings = json.loads(document_list)
                if not isinstance(mappings, list):
                    raise HTTPException(
                        status_code=400,
                        detail="document_list must be a JSON array of objects"
                    )

                mapping_dict_for_validation = {}
                for idx, mapping in enumerate(mappings):
                    if not isinstance(mapping, dict):
                        raise HTTPException(
                            status_code=400,
                            detail=f"Mapping item {idx} must be an object with 'filename' and 'document_id' fields"
                        )
                    filename = mapping.get("filename")
                    doc_id = mapping.get("document_id")
                    if not filename:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Mapping item {idx} missing 'filename' field"
                        )
                    if doc_id is not None:
                        InputValidator.validate_ingestion_id(doc_id)
                    mapping_dict_for_validation[filename] = doc_id
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid JSON in document_list: {str(e)}"
                )

        # Parse and validate document_id format early (without file count check - that requires actual file list)
        elif document_id:
            document_id_list_for_validation = [d.strip() for d in document_id.split(',') if d.strip()]
            for doc_id in document_id_list_for_validation:
                InputValidator.validate_ingestion_id(doc_id)

        # === EXPENSIVE ZIP EXPANSION (now safe, request shape is validated) ===
        zip_upload_filenames = [
            upload.filename
            for upload in files
            if upload.filename and ZipIngestion.is_zip_file(upload.filename, upload.content_type)
        ]
        non_zip_upload_count = len(files) - len(zip_upload_filenames)

        zip_ingestion = ZipIngestion()
        files, rejected_files = await zip_ingestion.expand_and_validate_uploads(files)

        if zip_upload_filenames:
            extracted_file_count = max(0, len(files) - non_zip_upload_count)
            for zip_filename in zip_upload_filenames:
                await _emit_ingestion_event(
                    event_type="memory.ingestion.zip.extracted",
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                    status="success",
                    payload={
                        "description": "ZIP file extracted and contents validated",
                        "severity": "info",
                        "zip_filename": zip_filename,
                        "extracted_file_count": extracted_file_count,
                    },
                )

        if len(files) > InputValidator.MAX_FILES_PER_REQUEST:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Maximum files per request exceeded "
                    f"({InputValidator.MAX_FILES_PER_REQUEST}). "
                    f"Received {len(files)} valid file(s) after ZIP expansion."
                ),
            )

        def _standardize_rejection_reason(rejected: dict) -> str:
            reason = str(rejected.get("reason", "Rejected during validation"))
            lower_reason = reason.lower()
            source_zip = rejected.get("source_zip")

            if source_zip:
                return f"Zip related issue: {reason}"

            if "file type" in lower_reason or "extension" in lower_reason or "format" in lower_reason:
                return f"File format issue: {reason}"

            return reason

        rejected_document_entries: list[DocumentInfo] = []
        if rejected_files:
            for rejected in rejected_files:
                rejected_name = str(rejected.get("filename") or rejected.get("source_zip") or "unknown")
                actual_size = rejected.get("actual_size_bytes")
                rejected_size = actual_size if isinstance(actual_size, int) else 0

                await _emit_ingestion_event(
                    event_type="memory.ingestion.file.rejected",
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                    status="failure",
                    payload={
                        "description": _standardize_rejection_reason(rejected),
                        "severity": "warning",
                        "filename": rejected_name,
                        "file_size_bytes": rejected_size,
                        "rejection_reason": _normalize_rejection_reason(rejected),
                    },
                )

                rejected_document_entries.append(
                    DocumentInfo(
                        document_id=str(uuid.uuid4()),
                        filename=rejected_name,
                        file_size=rejected_size,
                        status=IngestionStatus.FAILED,
                        version=0,
                        is_latest=False,
                        minio_path="",
                        kafka_published=False,
                        error_message=_standardize_rejection_reason(rejected),
                    )
                )

        if not files:
            generated_ingestion_id = ingestion_id or str(uuid.uuid4())
            created_at = datetime.utcnow().isoformat()
            return IngestionResponse(
                ingestion_id=generated_ingestion_id,
                ingestion_status=IngestionStatus.FAILED.value,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                total_documents=len(rejected_document_entries),
                successful_uploads=0,
                failed_uploads=len(rejected_document_entries),
                documents=rejected_document_entries,
                created_at=created_at,
                message="No valid files found for ingestion",
                metadata={
                    "trace_id": trace_id,
                },
            )

        # === FILE-DEPENDENT VALIDATIONS (now that we have actual file list from ZIP expansion) ===
        document_id_list = []

        # OPTION 1: JSON Mapping (Recommended) - Explicit filename-to-document_id mapping
        if mapping_dict_for_validation is not None:
            uploaded_filenames = {f.filename for f in files}
            mapped_filenames = set(mapping_dict_for_validation.keys())
            missing_in_mapping = uploaded_filenames - mapped_filenames
            extra_in_mapping = mapped_filenames - uploaded_filenames
            if missing_in_mapping:
                raise HTTPException(
                    status_code=400,
                    detail=f"Files missing from document_list: {list(missing_in_mapping)}"
                )
            if extra_in_mapping:
                raise HTTPException(
                    status_code=400,
                    detail=f"document_list contains filenames not in upload: {list(extra_in_mapping)}"
                )
            document_id_list = [mapping_dict_for_validation.get(f.filename) for f in files]
            _validate_no_duplicate_document_ids(
                [doc_id for doc_id in document_id_list if doc_id is not None],
                "document_list",
            )
            amendments_count = sum(1 for doc_id in document_id_list if doc_id is not None)
            new_docs_count = len(document_id_list) - amendments_count
            logger.info(
                f"JSON Mapping mode: {len(files)} files mapped - "
                f"{amendments_count} amendments, {new_docs_count} new documents"
            )

        # OPTION 2: Legacy comma-separated document_id (Position-Based)
        elif document_id_list_for_validation is not None:
            document_id_list = document_id_list_for_validation

            if len(document_id_list) != len(files):
                raise HTTPException(
                    status_code=400,
                    detail=f"document_id count ({len(document_id_list)}) must match files count ({len(files)}). "
                           f"Provided IDs: {len(document_id_list)}, Files: {len(files)}"
                )

            _validate_no_duplicate_document_ids(document_id_list, "document_id")
            logger.info(f"Legacy position-based mode: {len(document_id_list)} document ID(s) provided")

        validation_context = create_validation_context(headers, "ingestion")
        logger.info(
            f"Ingestion request - operation: {validation_context['operation']}, "
            f"tenant: {validation_context['tenant_id']}, "
            f"context: {validation_context['classification_context']}, "
            f"language: {validation_context['language']}, "
            f"trace_id: {validation_context.get('trace_id', 'N/A')}, "
            f"product_caller: {product_caller or 'N/A'}, "
            f"transaction_id: {transaction_id or 'N/A'}"
        )

        safe_tenant_id = InputValidator.sanitize_for_logging(tenant_id)
        safe_filenames = [
            InputValidator.sanitize_for_logging(f.filename) for f in files if f.filename
        ]

        logger.info(
            f"Validated ingestion request - tenant: {safe_tenant_id}, "
            f"context: {classification_context}, language: {language}, "
            f"files: {len(files)}, trace_id: {trace_id}"
        )

        # All files routed to async Kafka-based batch processing
        logger.info(
            f"Routing to ASYNC batch processing (Kafka) - file_count: {len(files)}, "
            f"tenant: {safe_tenant_id}, trace_id: {trace_id}"
        )

        # Validate tenant configuration and get credentials

        litellm_proxy_url = os.getenv("LITELLM_PROXY_URL")
        embedding_model = None
        chunking_strategy = None  # Will be set from tenant config
        team_id = None
        team_key = None

        logger.info(f"Using LiteLLM proxy: {litellm_proxy_url}, model: {embedding_model}")

        from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
            TenantConfigRepository,
        )

        tenant_repo = TenantConfigRepository()

        try:
            tenant_config = tenant_repo.get_tenant_config(tenant_id, classification_context)

            if not tenant_config:
                logger.error(f"Tenant config not found for {tenant_id}/{classification_context}")
                await _emit_tenant_config_not_found_event(
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    trace_id=trace_id,
                    transaction_id=transaction_id,
                )
                tenant_config_not_found_emitted = True
                raise HTTPException(
                    status_code=404,
                    detail=f"Tenant configuration not found for {tenant_id}/{classification_context}. Please configure tenant settings in database before ingestion.",
                )

            if not hasattr(tenant_config, "litellm_team_id") or not tenant_config.litellm_team_id:
                logger.error(f"Tenant {tenant_id} missing litellm_team_id")
                raise HTTPException(
                    status_code=400,
                    detail="Tenant configuration incomplete: missing litellm_team_id. Please configure tenant properly.",
                )

            if not hasattr(tenant_config, "litellm_team_key") or not tenant_config.litellm_team_key:
                logger.error(f"Tenant {tenant_id} missing litellm_team_key")
                raise HTTPException(
                    status_code=400,
                    detail="Tenant configuration incomplete: missing litellm_team_key. Please configure tenant properly.",
                )

            # Use tenant credentials
            team_id = tenant_config.litellm_team_id
            team_key = tenant_config.litellm_team_key
            embedding_model = getattr(tenant_config, "embedding_model_id", None)
            if not embedding_model:
                logger.error(f"Tenant {tenant_id} missing embedding_model_id")
                raise HTTPException(
                    status_code=400,
                    detail="Tenant configuration incomplete: missing embedding_model_id. Please configure tenant properly.",
                )
            should_generate_presigned_url = getattr(tenant_config, "generate_presigned_url", False)
            presigned_url_expiry_minutes = getattr(
                tenant_config, "presigned_url_expiry_minutes", 1440
            )
            
            # Get chunking strategy from tenant config (with fallback to paragraph)
            chunking_strategy = getattr(tenant_config, "chunking_strategy", "paragraph")

            logger.info(f"Using tenant credentials - tenant: {tenant_id}, team_id: {team_id}")
            logger.info(f"Using chunking strategy from tenant config: {chunking_strategy}")
            logger.info(f"Using embedding model from tenant config: {embedding_model}")

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error retrieving tenant config: {e!s}")
            raise HTTPException(
                status_code=500, detail=f"Failed to retrieve tenant configuration: {e!s}"
            )
        finally:
            tenant_repo.close()

        # Initialize batch ingestion service
        batch_service = BatchIngestionService()

        try:
            # Process batch (uploads to MinIO + publishes to Kafka)
            batch_response = await batch_service.ingest_batch(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                files=files,
                ingestion_id=ingestion_id,
                trace_id=trace_id,
                transaction_id=transaction_id,
                source_id=source_id,
                document_ids=document_id_list if document_id_list else None,
                litellm_proxy_url=litellm_proxy_url,
                litellm_team_id=team_id,
                litellm_team_key=team_key,
                embedding_model=embedding_model,
                chunking_strategy=chunking_strategy,
                embedding_batch_size=tenant_config.embedding_batch_size,
                embedding_max_text_chars=tenant_config.embedding_max_text_chars,
                embedding_request_connect_timeout=tenant_config.embedding_request_connect_timeout,
                embedding_request_read_timeout=tenant_config.embedding_request_read_timeout,
                embedding_request_timeout_retries=tenant_config.embedding_request_timeout_retries,
                should_generate_presigned_url=should_generate_presigned_url,
                presigned_url_expiry_minutes=presigned_url_expiry_minutes,
            )

            logger.info(
                f"Batch ingestion initiated - ingestion_id: {batch_response.ingestion_id}, "
                f"total: {batch_response.total_documents}, "
                f"success: {batch_response.successful_uploads}, "
                f"failed: {batch_response.failed_uploads}"
            )

            if rejected_document_entries:
                batch_response.documents.extend(rejected_document_entries)
                batch_response.total_documents += len(rejected_document_entries)
                batch_response.failed_uploads += len(rejected_document_entries)
                batch_response.ingestion_status = calculate_batch_status(batch_response.documents)

            return batch_response

        except HTTPException as he:
            logger.error(f"HTTP error in batch ingestion: {he!s}")
            raise
        except Exception as e:
            logger.error(f"Error in batch ingestion: {e!s}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}")
        finally:
            batch_service.close()
    except HTTPException as he:
        if (
            not tenant_config_not_found_emitted
            and he.status_code == 404
            and "Tenant configuration not found" in str(he.detail)
        ):
            await _emit_tenant_config_not_found_event(
                tenant_id=headers.get("tenant_id", "unknown-tenant"),
                classification_context=headers.get("classification_context", "unknown"),
                language=headers.get("language", "unknown"),
                trace_id=headers.get("trace_id") or str(uuid.uuid4()),
                transaction_id=headers.get("transaction_id"),
            )
        raise
    except Exception as e:
        logger.error(f"Error in create_ingestion: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}")
@app.get("/v1/ingestions/{ingestion_id}", response_model=IngestionResponse)
async def get_ingestion_status(
    ingestion_id: str,
    headers: dict = Depends(validate_ingestion_headers),
    authorization: TokenClaims = Depends(get_token_claims),
    version: int | None = None,
):
    """
    Get the status of an ingestion request from dynamic table

    Args:
        ingestion_id: The ingestion ID to query
        headers: Validated tenant headers (tenant-id, classification-context, language)
        version: Specific version (optional, defaults to latest)

    Returns:
        IngestionResponse with current status (latest version or specific version)
    """
    try:
        # Extract and validate headers
        tenant_id = headers["tenant_id"]
        classification_context = headers["classification_context"]
        language = headers["language"]
        trace_id = headers.get("trace_id") or str(uuid.uuid4())
        product_caller = headers.get("product_caller")
        transaction_id = headers.get("transaction_id")

        # Validate path and query parameters
        ingestion_id = InputValidator.validate_ingestion_id(ingestion_id)
        if version is not None:
            version = InputValidator.validate_version(version, allow_negative=True)

        table_name = f"{tenant_id}_{classification_context}_{language}_Ingestions"

        logger.info(
            f"Getting ingestion status from {table_name} - "
            f"ingestion_id: {ingestion_id}, "
            f"version: {version if version else 'latest'}, "
            f"trace_id: {trace_id}, "
            f"product_caller: {product_caller or 'N/A'}, "
            f"transaction_id: {transaction_id or 'N/A'}"
        )

        # Initialize ingestion service
        ingestion_service = IngestionService()

        try:
            # Get ingestion status (latest or specific version)
            ingestion_record = await ingestion_service.get_ingestion_status(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                version=version,
            )

            if not ingestion_record:
                raise HTTPException(
                    status_code=404,
                    detail=f"Ingestion {ingestion_id} (version {version if version else 'latest'}) not found for tenant {tenant_id}",
                )

            return ingestion_record

        finally:
            ingestion_service.close()

    except HTTPException as he:
        logger.error(f"HTTP error in get_ingestion_status: {he!s}")
        raise he
    except Exception as e:
        logger.error(f"Error in get_ingestion_status: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}")


@app.post(
    "/v1/retrieval",
    response_model=RetrievalResponse,
    response_model_exclude_none=True,
)
async def retrieve_documents(
    request: RetrievalRequest,
    background_tasks: BackgroundTasks,
    headers: dict = Depends(validate_retrieval_headers),
    authorization: TokenClaims = Depends(get_token_claims),
):
    """
    Unified retrieve endpoint supporting multiple retrieval methods

    Retrieves similar chunks based on the tenant's configured retrieval method.
    Supports hybrid (vector + BM25), BM25 (keyword), and semantic (vector-only) search.

    The retrieval method is determined by:
    1. Checking the tenant's retrieval_method setting in tenant_config (hybrid, bm25, semantic)
    2. Defaults to hybrid if not configured

    When an ingestion_id is provided, the system automatically retrieves the latest version
    from PostgreSQL (using is_latest flag) to ensure only current document versions are returned.

    Args:
        request: RetrievalRequest with:
            - search_query (required): Natural language or keyword search query
            - ingestion_id (optional): Filter to specific document (latest version fetched automatically)
            - chunk_limit (optional): Results per page (default=10, max=100)
            - filter_criteria (optional): Similarity threshold and source_id filter
        tenant_id: Tenant identifier (header)
        classification_context: Classification context (header)
        language: Language code (header)

    Returns:
        RetrievalResponse with matching chunks based on configured retrieval method

    Note:
        LLM summary is always generated and included in retrieval response.
        The LLM model is configured per tenant in tenant_config.model_name field.
    """
    try:
        tenant_config_not_found_emitted = False
        retrieval_started_at = time.perf_counter()
        _span = otel_trace.get_current_span()
        failed_step = "header_extraction"
        query_hash = "unknown"
        # Extract and validate headers
        tenant_id = headers["tenant_id"]
        classification_context = headers["classification_context"]
        language = headers["language"]
        trace_id = headers.get("trace_id") or str(uuid.uuid4())
        product_caller = headers.get("product_caller")
        transaction_id = headers.get("transaction_id")

        # Validate request parameters
        failed_step = "request_validation"
        search_query = InputValidator.validate_search_query(request.search_query)

        normalized_query = QueryNormalizer.normalize_query(search_query)
        query_hash = f"sha256:{hashlib.sha256(normalized_query.encode('utf-8')).hexdigest()}"
        logger.info(
            f"Query normalization - Original: '{search_query[:50]}...' -> "
            f"Normalized: '{normalized_query[:50]}...' (length: {len(search_query)} -> {len(normalized_query)})"
        )

        # Normalize ingestion_id to list format for consistent handling
        if request.ingestion_id is not None:
            if isinstance(request.ingestion_id, str):
                if not request.ingestion_id:  # Empty string
                    raise HTTPException(status_code=400, detail="ingestion_id string cannot be empty")
                ingestion_ids = [InputValidator.validate_ingestion_id(request.ingestion_id)]
            elif isinstance(request.ingestion_id, list):
                if not request.ingestion_id:  # Empty list
                    raise HTTPException(status_code=400, detail="ingestion_id list cannot be empty")
                ingestion_ids = [InputValidator.validate_ingestion_id(iid) for iid in request.ingestion_id]
            else:
                raise HTTPException(status_code=400, detail="ingestion_id must be string or list of strings")
        else:
            ingestion_ids = None

        if request.document_id:
            document_id = InputValidator.validate_ingestion_id(
                request.document_id
            )  # Same validation as ingestion_id
        else:
            document_id = None

        if request.source_id:
            source_id = InputValidator.validate_source_id(request.source_id)
        else:
            source_id = None

        # Validate top_k/chunk_limit if provided
        chunk_limit = InputValidator.validate_top_k(
            request.chunk_limit if hasattr(request, "chunk_limit") else None
        )

        # Extract source_id (project_id value) for project-scoped retrieval
        source_id = request.source_id or None

        # Auto-detect source_id from database when ingestion_id is provided
        # This ensures retrieval searches in the same collection where documents were ingested
        # Database source_id takes precedence over request source_id for consistency
        if ingestion_ids:
            failed_step = "source_id_resolution"
            ingestion_repo = IngestionRepository()
            try:
                # Validate that all ingestion IDs have the same source_id
                detected_source_ids = set()
                all_docs_found = True
                
                for iid in ingestion_ids:
                    docs = ingestion_repo.get_documents_by_ingestion_id(
                        ingestion_id=iid,
                        tenant_id=tenant_id,
                        classification_context=classification_context,
                        language=language,
                    )
                    if docs and len(docs) > 0:
                        # Get source_id from first document (all docs in batch share same source_id)
                        db_source_id = docs[0].get("source_id")
                        detected_source_ids.add(db_source_id)
                    else:
                        logger.warning(f"No documents found for ingestion_id={iid}")
                        all_docs_found = False
                
                # Validate all ingestion IDs have the same source_id
                if len(detected_source_ids) > 1:
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Multiple ingestion IDs must belong to the same source_id. Found: {detected_source_ids}"
                    )
                
                if detected_source_ids:
                    db_source_id = detected_source_ids.pop()  # Get the single source_id
                    if db_source_id:
                        if source_id and source_id != db_source_id:
                            logger.warning(
                                f"Request source_id='{source_id}' differs from DB source_id='{db_source_id}'. "
                                f"Using DB value for consistency."
                            )
                        source_id = db_source_id
                        logger.info(
                            f"source_id='{source_id}' from ingestion_ids={ingestion_ids}"
                        )
                    else:
                        # Documents were ingested without source_id, use default tenant collection
                        if source_id:
                            logger.warning(
                                f"Request has source_id='{source_id}' but ingestion_ids '{ingestion_ids}' were stored without source_id. "
                                f"Using default tenant collection for consistency."
                            )
                        source_id = None
                        logger.info(
                            f"Ingestion IDs {ingestion_ids} have no source_id, using default tenant collection"
                        )
                elif not all_docs_found:
                    logger.warning(f"No documents found for any of the ingestion_ids={ingestion_ids}")
            except HTTPException:
                raise  # Re-raise HTTPException for proper error handling
            except Exception as e:
                logger.warning(f"Failed to auto-detect source_id from ingestion IDs {ingestion_ids}: {e}")
            finally:
                ingestion_repo.close()

        # Create validated request object for downstream use (immutable pattern)
        validated_request = RetrievalRequest(
            search_query=search_query,
            ingestion_id=ingestion_ids,  # Pass normalized list or None
            document_id=document_id,
            chunk_limit=chunk_limit,
            source_id=source_id,
            filter_criteria=request.filter_criteria,
            method_one_retrieval=request.method_one_retrieval,
        )

        # Create validation context for logging
        validation_context = create_validation_context(headers, "retrieval")
        safe_query = InputValidator.sanitize_for_logging(search_query)

        logger.info(
            f"Retrieval request - operation: {validation_context['operation']}, "
            f"tenant: {validation_context['tenant_id']}, "
            f"context: {validation_context['classification_context']}, "
            f"language: {validation_context['language']}, "
            f"query: {safe_query[:50]}..., "
            f"trace_id: {validation_context.get('trace_id', 'N/A')}"
        )
        # Load tenant config to determine retrieval method and LLM settings
        from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
            TenantConfigRepository,
        )

        tenant_repo = TenantConfigRepository()

        try:
            failed_step = "tenant_config_lookup"
            tenant_config = tenant_repo.get_tenant_config(tenant_id, classification_context)
            if not tenant_config:
                logger.error(f"Tenant config not found for {tenant_id}/{classification_context}")
                await _emit_tenant_config_not_found_event(
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    trace_id=trace_id,
                    transaction_id=headers.get("transaction_id"),
                )
                tenant_config_not_found_emitted = True
                raise HTTPException(
                    status_code=404,
                    detail=f"Tenant configuration not found for {tenant_id}/{classification_context}. Please configure tenant settings in database.",
                )
            retrieval_method = (tenant_config.retrieval_method).lower()
            if retrieval_method not in {"semantic", "hybrid"}:
                logger.error("Invalid retrieval_method in tenant config: %s", retrieval_method)
                raise HTTPException(
                    status_code=400,
                    detail="retrieval method must be one of: semantic, hybrid",
                )

            llm_model = tenant_config.model_name
            rerank_chunks_enabled = getattr(tenant_config, "rerank_chunks", False)

            logger.info(
                f"Using tenant config from database - retrieval_method: {retrieval_method}, "
                f"model_name: {llm_model}, rerank_chunks: {rerank_chunks_enabled}"
            )
            
            # Validate ingestion_ids count against tenant limit
            max_ingestion_ids = getattr(tenant_config, "retrieval_max_ingestion_ids", 5)
            if ingestion_ids and len(ingestion_ids) > max_ingestion_ids:
                logger.warning(
                    f"Ingestion ID limit exceeded for tenant {tenant_id}: "
                    f"requested {len(ingestion_ids)}, limit {max_ingestion_ids}"
                )
                raise HTTPException(
                    status_code=400,
                    detail=f"Maximum {max_ingestion_ids} ingestion IDs allowed per retrieval request "
                           f"for this tenant. Received {len(ingestion_ids)}. "
                )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error retrieving tenant config: {e!s}")
            raise HTTPException(
                status_code=500, detail=f"Failed to retrieve tenant configuration: {e!s}"
            )
        finally:
            tenant_repo.close()

        default_top_k_from_env = safe_int_env("RETRIEVAL_DEFAULT_TOP_K", 10)
        default_top_k = normalize_multiple_of_five(default_top_k_from_env)
        multiplication_factor = max(
            1.0,
            float(getattr(tenant_config, "retrieval_multiplication_factor", 1.0) or 1.0),
        )

        effective_top_k = request.chunk_limit if request.chunk_limit is not None else default_top_k
        candidate_k = max(effective_top_k, int(round(effective_top_k * multiplication_factor)))

# [DRY-RUN]         await emit_ingestion_custom_event(
# [DRY-RUN]             event_type="memory.retrieval.request.received",
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             status="success",
# [DRY-RUN]             actor_type="user",
# [DRY-RUN]             payload={
# [DRY-RUN]                 "description": "Search/retrieval request received at retrieval endpoint",
# [DRY-RUN]                 "severity": "info",
# [DRY-RUN]                 "query_hash": query_hash,
# [DRY-RUN]                 "classification_context": classification_context,
# [DRY-RUN]                 "language": language,
# [DRY-RUN]                 "retrieval_method": retrieval_method,
# [DRY-RUN]                 "top_k": effective_top_k,
# [DRY-RUN]                 "transaction_id": transaction_id,
# [DRY-RUN]                 "product_caller": product_caller,
# [DRY-RUN]             },
# [DRY-RUN]         )

        similarity_threshold = (
            request.filter_criteria.similarity_percentage / 100.0
            if request.filter_criteria
            else 0.0
        )

        def _arc_chunk_score(chunk: Any) -> float:
            """Extract a normalized [0,1] similarity score from ARC chunk payloads."""
            if isinstance(chunk, dict):
                if chunk.get("score") is not None:
                    return float(chunk.get("score", 0.0) or 0.0)
                if chunk.get("cosine_similarity") is not None:
                    return float(chunk.get("cosine_similarity", 0.0) or 0.0)
                if chunk.get("similarity_percentage") is not None:
                    return float(chunk.get("similarity_percentage", 0.0) or 0.0) / 100.0

            score = getattr(chunk, "score", None)
            if score is not None:
                return float(score or 0.0)

            cosine_similarity = getattr(chunk, "cosine_similarity", None)
            if cosine_similarity is not None:
                return float(cosine_similarity or 0.0)

            similarity_percentage = getattr(chunk, "similarity_percentage", None)
            if similarity_percentage is not None:
                return float(similarity_percentage or 0.0) / 100.0

            return 0.0

        def _filter_arc_chunks_for_response(chunks: list[Any]) -> list[Any]:
            filtered = [
                chunk for chunk in chunks
                if _arc_chunk_score(chunk) >= similarity_threshold
            ]
            return filtered[:effective_top_k]

        def _to_arc_chunk_results(chunks: list[Any]) -> list[ChunkResult]:
            converted: list[ChunkResult] = []
            for chunk in chunks:
                if isinstance(chunk, ChunkResult):
                    converted.append(chunk)
                    continue
                if isinstance(chunk, dict):
                    try:
                        converted.append(ChunkResult(**chunk))
                    except Exception:
                        continue
            return converted

        logger.info(
            f"Retrieval request - "
            f"query: '{search_query}', "
            f"ingestion_ids: {ingestion_ids}, "
            f"tenant: {tenant_id}, "
            f"context: {classification_context}, "
            f"language: {language}"
        )

        # Default to hybrid or semantic (both use vector search endpoint)
        logger.info("Routing to vector search (hybrid/semantic) retrieval")

        # Get LiteLLM configuration from environment
        litellm_proxy_url = os.getenv("LITELLM_PROXY_URL")

        team_id = None
        team_key = None

        if tenant_config:
            team_id = getattr(tenant_config, "litellm_team_id", None)
            team_key = getattr(tenant_config, "litellm_team_key", None)
            if team_id and team_key:
                litellm_api_key = team_key
                logger.info(f"Retrieved team credentials for retrieval - team_id: {team_id}")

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
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Invalid source_id '{source_id}': active project embedding dimension "
                        f"not found for tenant/context/language"
                    ),
                )

            logger.info(
                "Project flow retrieval using embedding dimension from project table: %s",
                project_embedding_dimension,
            )
        elif source_id:
            logger.info(
                "Non-SOP project flow retrieval: using env-based embedding dimension (context=%s)",
                classification_context,
            )

        embedding_service = LiteLLMEmbeddingService(
            proxy_url=litellm_proxy_url,
            api_key=litellm_api_key,
            model=getattr(tenant_config, "embedding_model_id", "cohere.embed-multilingual-v3"),
            team_id=team_id,
            embedding_dimensions=project_embedding_dimension,
            embedding_batch_size=tenant_config.embedding_batch_size,
            embedding_max_text_chars=tenant_config.embedding_max_text_chars,
            embedding_request_connect_timeout=tenant_config.embedding_request_connect_timeout,
            embedding_request_read_timeout=tenant_config.embedding_request_read_timeout,
            embedding_request_timeout_retries=tenant_config.embedding_request_timeout_retries,
            llm_request_timeout=tenant_config.litellm_llm_request_timeout,
        )

        # ── ARC Enriched Retrieval Pipeline ──
        # When both arc_retrieval and method_one_retrieval are true, ARC takes precedence.
        # Method One will run after ARC completes only if ARC is not enabled.
        if request.arc_retrieval:
            import time as _time
            arc_start_time = _time.time()
            logger.info("ARC retrieval enabled — routing to ARC pipeline")

            # ── Relevance Classification Layer ──
            # Controlled by ARC_RELEVANCE_CLASSIFIER_ENABLED env var (default: true).
            # Set to "false" to bypass classification and always run the ARC pipeline.
            _arc_classifier_enabled = os.getenv("ARC_RELEVANCE_CLASSIFIER_ENABLED", "true").strip().lower() == "true"
            if _arc_classifier_enabled:
                _classifier = RelevanceClassifierService()
                _relevance_label = _classifier.classify(
                    query=search_query,
                    llm_service=embedding_service,
                    llm_model=llm_model,
                )
            else:
                logger.info("ARC relevance classifier disabled via ARC_RELEVANCE_CLASSIFIER_ENABLED — skipping classification")
                _relevance_label = "RELEVANT"

            if _relevance_label == "NOT_RELEVANT":
                logger.info(
                    "ARC relevance classifier: NOT_RELEVANT — skipping ARC pipeline for query: %.80s",
                    search_query,
                )
# [DRY-RUN]                 await emit_retrieval_completed_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     query_hash=query_hash,
# [DRY-RUN]                     result_count=0,
# [DRY-RUN]                     total_latency_ms=round((time.perf_counter() - retrieval_started_at) * 1000),
# [DRY-RUN]                     cache_used=False,
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
                _span.set_attribute("retrieval.result_count", 0)
                _span.set_attribute("retrieval.total_latency_ms", round((time.perf_counter() - retrieval_started_at) * 1000))
                _span.set_attribute("retrieval.arc", True)
                _span.set_attribute("retrieval.arc.relevance", "not_relevant")
                return RetrievalResponse(
                    search_query=search_query,
                    total_results=0,
                    chunks=[],
                    llm_response=(
                        "The retrieved documents do not contain sufficient information to answer this question."
                    ),
                    warnings=[
                        "Query classified as NOT_RELEVANT to ARC — retrieval skipped."
                    ],
                    metadata={
                        "tenant_id": tenant_id,
                        "classification_context": classification_context,
                        "language": language,
                        "arc_retrieval": True
                    },
                )
            logger.info(
                "ARC relevance classifier: RELEVANT — proceeding with ARC pipeline for query: %.80s",
                search_query,
            )

            arc_llm_usage_start = len(getattr(embedding_service, "llm_usage_history", []))

            arc_collection_name = resolve_collection_name(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=None,
            )

            # ARC cache key
            arc_cache_service = get_redis_cache_service()
            sections_hash = (
                hashlib.sha256(
                    ",".join(sorted(request.requested_sections)).encode()
                ).hexdigest()[:8]
                if request.requested_sections
                else "all"
            )
            skip_flags = f"QO{int(request.skip_query_optimization)}"
            similarity_key = (
                f"S{request.filter_criteria.similarity_percentage:.2f}"
                if request.filter_criteria
                else "S0.00"
            )
            arc_cache_key = (
                f"{tenant_id}:{classification_context}:{language}:"
                f"{QueryNormalizer.hash_query(normalized_query)}:"
                f"{retrieval_method}:{effective_top_k}:"
                f"arc:{sections_hash}:{skip_flags}:{similarity_key}"
            )
            logger.info("ARC cache key: %s", arc_cache_key[:100])

            # Cache lookup
            arc_cache_lookup_start = _time.time()
            cached_arc_result = arc_cache_service.get(arc_cache_key)
            arc_cache_lookup_ms = (_time.time() - arc_cache_lookup_start) * 1000
            if cached_arc_result is not None:
                cached_arc_result = dict(cached_arc_result)
                cached_chunks = cached_arc_result.get("chunks") or []
                filtered_cached_chunks = _filter_arc_chunks_for_response(cached_chunks)
                chunks_changed = (
                    len(filtered_cached_chunks) != len(cached_chunks)
                    or filtered_cached_chunks != cached_chunks
                )
                cached_llm_response = cached_arc_result.get("llm_response")

                cached_arc_result["chunks"] = filtered_cached_chunks
                cached_arc_result["total_results"] = len(filtered_cached_chunks)

                if chunks_changed or cached_llm_response is None:
                    answer_service = LLMAnswerService()
                    cached_chunk_results = _to_arc_chunk_results(filtered_cached_chunks)
                    _arc_hit_llm_start = _time.time()
                    cached_arc_result["llm_response"] = answer_service.generate_arc_answer(
                        llm_service=embedding_service,
                        llm_model_name=llm_model,
                        query=search_query,
                        chunks=cached_chunk_results,
                        entities=cached_arc_result.get("entities") or [],
                        total_results=len(filtered_cached_chunks),
                    )
# [DRY-RUN]                     await emit_retrieval_llm_summary_generated_event(
# [DRY-RUN]                         tenant_id=tenant_id,
# [DRY-RUN]                         trace_id=trace_id,
# [DRY-RUN]                         transaction_id=transaction_id,
# [DRY-RUN]                         chunk_count=len(filtered_cached_chunks),
# [DRY-RUN]                         llm_model=llm_model,
# [DRY-RUN]                         latency_ms=round((_time.time() - _arc_hit_llm_start) * 1000),
# [DRY-RUN]                         user_id=authorization.user_id,
# [DRY-RUN]                     )
                    _span.set_attribute("retrieval.llm_summary.latency_ms", round((_time.time() - _arc_hit_llm_start) * 1000))
                    _span.set_attribute("retrieval.llm_summary.model", llm_model)
                    _span.set_attribute("retrieval.llm_summary.chunk_count", len(filtered_cached_chunks))
                else:
                    cached_arc_result["llm_response"] = cached_llm_response

                arc_total_ms = (_time.time() - arc_start_time) * 1000
                logger.info(
                    "ARC cache hit for query: %s — cache_lookup=%.1fms, total=%.1fms",
                    search_query[:50],
                    arc_cache_lookup_ms,
                    arc_total_ms,
                )
# [DRY-RUN]                 await emit_retrieval_cache_hit_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     query_hash=query_hash,
# [DRY-RUN]                     cache_latency_ms=round(arc_cache_lookup_ms),
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
# [DRY-RUN]                 await emit_retrieval_completed_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     query_hash=query_hash,
# [DRY-RUN]                     result_count=int(cached_arc_result.get("total_results", 0) or 0),
# [DRY-RUN]                     total_latency_ms=round((time.perf_counter() - retrieval_started_at) * 1000),
# [DRY-RUN]                     cache_used=True,
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
                _span.set_attribute("retrieval.cache.result", "hit")
                _span.set_attribute("retrieval.cache.latency_ms", round(arc_cache_lookup_ms))
                _span.set_attribute("retrieval.result_count", int(cached_arc_result.get("total_results", 0) or 0))
                _span.set_attribute("retrieval.total_latency_ms", round((time.perf_counter() - retrieval_started_at) * 1000))
                _span.set_attribute("retrieval.cache_used", True)
                _span.set_attribute("retrieval.arc", True)
                return RetrievalResponse(**cached_arc_result)

            logger.info(
                "ARC cache miss — cache_lookup=%.1fms, running full ARC pipeline",
                arc_cache_lookup_ms,
            )
# [DRY-RUN]             await emit_retrieval_cache_miss_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 query_hash=query_hash,
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.cache.result", "miss")
            _span.set_attribute("retrieval.cache.latency_ms", round(arc_cache_lookup_ms))
            _span.set_attribute("retrieval.arc", True)

            arc_pipeline_start = _time.time()
            failed_step = "arc_pipeline"
            arc_result = run_arc_pipeline(
                search_query=search_query,
                chunk_limit=effective_top_k,
                similarity_threshold=similarity_threshold,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                retrieval_method=retrieval_method,
                llm_model=llm_model,
                embedding_service=embedding_service,
                collection_name=arc_collection_name,
                skip_query_optimization=request.skip_query_optimization,
                requested_sections=request.requested_sections,
            )
            arc_pipeline_ms = (_time.time() - arc_pipeline_start) * 1000
            logger.info("ARC pipeline execution completed — latency=%.1fms", arc_pipeline_ms)

            arc_usage_entries = getattr(embedding_service, "llm_usage_history", [])[arc_llm_usage_start:]
            pipeline_metadata = arc_result.get("pipeline_metadata")
            query_opt_status = getattr(pipeline_metadata, "query_optimization", None)
            entity_selection_status = getattr(pipeline_metadata, "entity_selection", None)
            step_latencies = getattr(pipeline_metadata, "step_latencies_ms", None) or {}
            sub_query_count = int(getattr(pipeline_metadata, "sub_query_count", 1) or 1)
            arc_chunks = arc_result.get("chunks") or []
            arc_entities = arc_result.get("entities") or []

            source_ids = sorted(
                {
                    str(source_id)
                    for source_id in (
                        chunk.source_id if hasattr(chunk, "source_id") else chunk.get("source_id")
                        for chunk in arc_chunks
                    )
                    if source_id
                }
            )
            selected_entity_ids = [str(entity.slug) for entity in arc_entities if getattr(entity, "slug", None)]
            loaded_fields = sorted(
                {
                    str(field)
                    for entity in arc_entities
                    for field in (getattr(entity, "companion_data", None) or {}).keys()
                    if field
                }
            )
            summary_char_length = sum(
                len(str(getattr(entity, "companion_summary", "") or ""))
                for entity in arc_entities
            )

# [DRY-RUN]             await emit_arc_query_optimized_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 original_query_hash=query_hash,
# [DRY-RUN]                 optimized_query_count=sub_query_count,
# [DRY-RUN]                 optimization_status=str(query_opt_status or "unknown"),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step1_query_optimization", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.arc.query_optimization.sub_query_count", sub_query_count)
            _span.set_attribute("retrieval.arc.query_optimization.status", str(query_opt_status or "unknown"))
            _span.set_attribute("retrieval.arc.query_optimization.latency_ms", round(float(step_latencies.get("step1_query_optimization", 0.0) or 0.0)))

# [DRY-RUN]             await emit_arc_vector_retrieved_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 sub_query_count=sub_query_count,
# [DRY-RUN]                 collection_count=1,
# [DRY-RUN]                 collection_name=arc_collection_name,
# [DRY-RUN]                 retrieval_method=retrieval_method,
# [DRY-RUN]                 result_count=len(arc_chunks),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step2_vector_retrieval", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.vector_search.result_count", len(arc_chunks))
            _span.set_attribute("retrieval.vector_search.latency_ms", round(float(step_latencies.get("step2_vector_retrieval", 0.0) or 0.0)))
            _span.set_attribute("retrieval.vector_search.retrieval_method", retrieval_method)
            _span.set_attribute("retrieval.vector_search.top_k", effective_top_k)

# [DRY-RUN]             await emit_retrieval_vector_search_executed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 collection_name=arc_collection_name,
# [DRY-RUN]                 retrieval_method=retrieval_method,
# [DRY-RUN]                 top_k=effective_top_k,
# [DRY-RUN]                 result_count=len(arc_chunks),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step2_vector_retrieval", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )

# [DRY-RUN]             await emit_retrieval_deduplication_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 input_chunk_count=sub_query_count * effective_top_k,
# [DRY-RUN]                 output_chunk_count=len(arc_chunks),
# [DRY-RUN]                 removed_count=max(0, sub_query_count * effective_top_k - len(arc_chunks)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )

# [DRY-RUN]             await emit_arc_entity_identified_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 entity_count=int(getattr(pipeline_metadata, "total_candidates", 0) or 0),
# [DRY-RUN]                 source_ids=source_ids,
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step3_entity_identification", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.arc.entity_identification.entity_count", int(getattr(pipeline_metadata, "total_candidates", 0) or 0))
            _span.set_attribute("retrieval.arc.entity_identification.latency_ms", round(float(step_latencies.get("step3_entity_identification", 0.0) or 0.0)))

# [DRY-RUN]             await emit_arc_entity_selected_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 candidate_count=int(getattr(pipeline_metadata, "total_candidates", 0) or 0),
# [DRY-RUN]                 selected_count=len(selected_entity_ids),
# [DRY-RUN]                 selected_entity_ids=selected_entity_ids,
# [DRY-RUN]                 selection_method=str(entity_selection_status or "unknown"),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step4_entity_selection", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.arc.entity_selection.selected_count", len(selected_entity_ids))
            _span.set_attribute("retrieval.arc.entity_selection.method", str(entity_selection_status or "unknown"))
            _span.set_attribute("retrieval.arc.entity_selection.latency_ms", round(float(step_latencies.get("step4_entity_selection", 0.0) or 0.0)))

# [DRY-RUN]             await emit_arc_companion_loaded_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 entity_count=len([e for e in arc_entities if getattr(e, "companion_data", None)]),
# [DRY-RUN]                 loaded_fields=loaded_fields,
# [DRY-RUN]                 total_tokens_loaded=int(getattr(pipeline_metadata, "companion_budget_chars", 0) or 0),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step5_companion_loading", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.arc.companion_loading.latency_ms", round(float(step_latencies.get("step5_companion_loading", 0.0) or 0.0)))

# [DRY-RUN]             await emit_arc_companion_summarized_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 summary_char_length=summary_char_length,
# [DRY-RUN]                 summarized_entity_count=len([e for e in arc_entities if getattr(e, "companion_summary", None)]),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step6_companion_summary", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.arc.companion_summary.latency_ms", round(float(step_latencies.get("step6_companion_summary", 0.0) or 0.0)))

            def _usage_field(entry: dict, key: str) -> int:
                try:
                    return int(entry.get(key, 0) or 0)
                except (TypeError, ValueError):
                    return 0

            def _usage_cost_field(entry: dict, key: str) -> float:
                try:
                    return float(entry.get(key, 0.0) or 0.0)
                except (TypeError, ValueError):
                    return 0.0

            if query_opt_status not in {"skipped", "error_used_original"} and arc_usage_entries:
                usage_entry = arc_usage_entries[0]
# [DRY-RUN]                 await emit_arc_query_optimizer_token_usage_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     llm_model=llm_model,
# [DRY-RUN]                     prompt_tokens=_usage_field(usage_entry, "prompt_tokens"),
# [DRY-RUN]                     completion_tokens=_usage_field(usage_entry, "completion_tokens"),
# [DRY-RUN]                     total_tokens=_usage_field(usage_entry, "total_tokens"),
# [DRY-RUN]                     total_token_cost=str(_usage_cost_field(usage_entry, "total_cost_usd")),
# [DRY-RUN]                     latency_ms=round(float(step_latencies.get("step1_query_optimization", 0.0) or 0.0)),
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
                em_otel.record_token_usage(
                    purpose="arc_query_optimization",
                    model=llm_model,
                    prompt_tokens=_usage_field(usage_entry, "prompt_tokens"),
                    completion_tokens=_usage_field(usage_entry, "completion_tokens"),
                    total_tokens=_usage_field(usage_entry, "total_tokens"),
                    cost_usd=_usage_cost_field(usage_entry, "total_cost_usd"),
                    latency_ms=round(float(step_latencies.get("step1_query_optimization", 0.0) or 0.0)),
                    tenant_id=tenant_id,
                    user_id=authorization.user_id,
                )

            if entity_selection_status == "llm":
                usage_index = 1 if query_opt_status not in {"skipped", "error_used_original"} else 0
                if usage_index < len(arc_usage_entries):
                    usage_entry = arc_usage_entries[usage_index]
# [DRY-RUN]                     await emit_arc_entity_selector_token_usage_event(
# [DRY-RUN]                         tenant_id=tenant_id,
# [DRY-RUN]                         trace_id=trace_id,
# [DRY-RUN]                         transaction_id=transaction_id,
# [DRY-RUN]                         llm_model=llm_model,
# [DRY-RUN]                         prompt_tokens=_usage_field(usage_entry, "prompt_tokens"),
# [DRY-RUN]                         completion_tokens=_usage_field(usage_entry, "completion_tokens"),
# [DRY-RUN]                         total_tokens=_usage_field(usage_entry, "total_tokens"),
# [DRY-RUN]                         total_token_cost=str(_usage_cost_field(usage_entry, "total_cost_usd")),
# [DRY-RUN]                         latency_ms=round(float(step_latencies.get("step4_entity_selection", 0.0) or 0.0)),
# [DRY-RUN]                         user_id=authorization.user_id,
# [DRY-RUN]                     )
                    em_otel.record_token_usage(
                        purpose="arc_entity_selection",
                        model=llm_model,
                        prompt_tokens=_usage_field(usage_entry, "prompt_tokens"),
                        completion_tokens=_usage_field(usage_entry, "completion_tokens"),
                        total_tokens=_usage_field(usage_entry, "total_tokens"),
                        cost_usd=_usage_cost_field(usage_entry, "total_cost_usd"),
                        latency_ms=round(float(step_latencies.get("step4_entity_selection", 0.0) or 0.0)),
                        tenant_id=tenant_id,
                        user_id=authorization.user_id,
                    )

            answer_service = LLMAnswerService()
            filtered_arc_chunks = _filter_arc_chunks_for_response(arc_result.get("chunks") or [])
            arc_chunk_results = _to_arc_chunk_results(filtered_arc_chunks)
            _arc_miss_llm_start = _time.time()
            arc_llm_response = answer_service.generate_arc_answer(
                llm_service=embedding_service,
                llm_model_name=llm_model,
                query=search_query,
                chunks=arc_chunk_results,
                entities=arc_entities,
                total_results=len(filtered_arc_chunks),
            )
# [DRY-RUN]             await emit_retrieval_llm_summary_generated_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 chunk_count=len(arc_chunk_results),
# [DRY-RUN]                 llm_model=llm_model,
# [DRY-RUN]                 latency_ms=round((_time.time() - _arc_miss_llm_start) * 1000),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.llm_summary.latency_ms", round((_time.time() - _arc_miss_llm_start) * 1000))
            _span.set_attribute("retrieval.llm_summary.model", llm_model)
            _span.set_attribute("retrieval.llm_summary.chunk_count", len(arc_chunk_results))

            arc_response = RetrievalResponse(
                search_query=search_query,
                total_results=len(filtered_arc_chunks),
                chunks=filtered_arc_chunks,
                llm_response=arc_llm_response,
                entities=arc_result["entities"],
                pipeline_metadata=arc_result["pipeline_metadata"],
                warnings=arc_result["warnings"],
                metadata={
                    "tenant_id": tenant_id,
                    "classification_context": classification_context,
                    "language": language,
                    "collection_name": arc_collection_name,
                    "retrieval_method": retrieval_method,
                    "arc_retrieval": True,
                },
            )

            arc_response_size_bytes = len(
                json.dumps(arc_response.model_dump(), default=str).encode("utf-8")
            )

# [DRY-RUN]             await emit_arc_result_packaged_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 entity_count=len(arc_entities),
# [DRY-RUN]                 total_pipeline_latency_ms=round(float(getattr(pipeline_metadata, "latency_ms", 0.0) or 0.0)),
# [DRY-RUN]                 result_size_bytes=arc_response_size_bytes,
# [DRY-RUN]                 warnings_count=len(arc_result.get("warnings") or []),
# [DRY-RUN]                 latency_ms=round(float(step_latencies.get("step7_package_result", 0.0) or 0.0)),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )

            # Cache the ARC result
            arc_cache_store_start = _time.time()
            arc_cache_store_ms = 0.0
            try:
                arc_cache_data = arc_response.model_dump()
                arc_cache_service.set(arc_cache_key, arc_cache_data)
                arc_cache_store_ms = (_time.time() - arc_cache_store_start) * 1000
                logger.info("ARC result cached successfully — cache_store=%.1fms", arc_cache_store_ms)
# [DRY-RUN]                 await emit_retrieval_result_cached_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     query_hash=query_hash,
# [DRY-RUN]                     result_count=arc_response.total_results,
# [DRY-RUN]                     cache_store_latency_ms=round(arc_cache_store_ms),
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
                _span.set_attribute("retrieval.cache_store.latency_ms", round(arc_cache_store_ms))
                _span.set_attribute("retrieval.cache_store.result_count", arc_response.total_results)
            except Exception as cache_err:
                arc_cache_store_ms = (_time.time() - arc_cache_store_start) * 1000
                logger.warning("Failed to cache ARC result (%.1fms): %s", arc_cache_store_ms, cache_err)

            arc_total_ms = (_time.time() - arc_start_time) * 1000
            logger.info(
                "ARC retrieval complete — total=%.1fms (cache_lookup=%.1fms, pipeline=%.1fms, cache_store=%.1fms)",
                arc_total_ms,
                arc_cache_lookup_ms,
                arc_pipeline_ms,
                arc_cache_store_ms,
            )

# [DRY-RUN]             await emit_retrieval_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 query_hash=query_hash,
# [DRY-RUN]                 result_count=arc_response.total_results,
# [DRY-RUN]                 total_latency_ms=round((time.perf_counter() - retrieval_started_at) * 1000),
# [DRY-RUN]                 cache_used=False,
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.result_count", arc_response.total_results)
            _span.set_attribute("retrieval.total_latency_ms", round((time.perf_counter() - retrieval_started_at) * 1000))
            _span.set_attribute("retrieval.cache_used", False)

            return arc_response

        # ── Non-ARC Retrieval Flow ──
        logger.info("Generating query embedding using team credentials...")
        query_embedding = embedding_service.generate_embedding(normalized_query)

        # Resolve collection name using unified routing logic
        collection_name = resolve_collection_name(
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            source_id=source_id,
        )

        # Initialize specified_version as None - will be determined from PostgreSQL if ingestion_ids provided
        specified_version = None

        # When ingestion_ids are provided, fetch latest version from PostgreSQL
        # This ensures PostgreSQL is the source of truth for document versioning
        # Note: For multiple ingestion IDs, we check the first ID to determine version strategy
        if ingestion_ids:
            ingestion_repo = IngestionRepository()
            try:
                # Query database to get documents for the first ingestion_id
                docs = ingestion_repo.get_documents_by_ingestion_id(
                    ingestion_id=ingestion_ids[0],  # Check first ID for version info
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                )
                if docs and len(docs) > 0:
                    # Find documents marked as latest (is_latest=True)
                    latest_docs = [doc for doc in docs if doc.get("is_latest") is True]
                    if latest_docs:
                        # Get version number from the latest document
                        latest_version = latest_docs[0].get("version")
                        if latest_version is not None:
                            specified_version = latest_version
                            logger.info(
                                f"Fetched latest version {latest_version} from PostgreSQL "
                                f"for ingestion_ids={ingestion_ids} - will retrieve only latest version from Milvus"
                            )
                        else:
                            logger.warning(
                                f"Latest document found but version is None for ingestion_ids={ingestion_ids}"
                            )
                    else:
                        logger.warning(
                            f"No documents with is_latest=True found for ingestion_ids={ingestion_ids}"
                        )
                else:
                    logger.warning(f"No documents found for ingestion_ids={ingestion_ids}")
            except Exception as e:
                logger.warning(f"Failed to fetch latest version from PostgreSQL for ingestion_ids {ingestion_ids}: {e}")
            finally:
                ingestion_repo.close()

        logger.info(
            "Retrieval execution - method=%s, effective_top_k=%s, candidate_k=%s, multiplier=%.2f, threshold=%.3f",
            retrieval_method,
            effective_top_k,
            candidate_k,
            multiplication_factor,
            similarity_threshold,
        )

        
        cache_service = get_redis_cache_service()
        metrics_tracker = get_cache_metrics_tracker()
        
        cache_key = QueryNormalizer.generate_cache_key(
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            query=normalized_query,  # Use normalized query for cache key
            retrieval_method=retrieval_method,
            top_k=effective_top_k,
            ingestion_id=request.ingestion_id,  # Batch-level identifier for cache invalidation
            version=specified_version,
            source_id=request.source_id,
            rerank_enabled=rerank_chunks_enabled,
            similarity_threshold=similarity_threshold,
        )
        
        # Differentiate cache when method_one_retrieval is active
        if validated_request.method_one_retrieval:
            cache_key = cache_key + ":m1"
        
        logger.info(f"Cache key generated: {cache_key[:100]}...")
        
        cached_results = None
        with CacheTimer() as cache_lookup_timer:
            cached_results = cache_service.get(cache_key)
        
        if cached_results is not None:
            logger.info(f"Cache hit for query: {request.search_query[:50]}...")

# [DRY-RUN]             await emit_retrieval_cache_hit_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 query_hash=query_hash,
# [DRY-RUN]                 cache_latency_ms=round(cache_lookup_timer.elapsed_ms),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.cache.result", "hit")
            _span.set_attribute("retrieval.cache.latency_ms", round(cache_lookup_timer.elapsed_ms))

            cached_chunks = [ChunkResult(**chunk_data) for chunk_data in cached_results]
            
            total_results = len(cached_chunks)
            
            # Cache has sufficient results
            metrics_tracker.record_cache_hit(cache_lookup_timer.elapsed_ms, tenant_id=tenant_id)
            
            # Limit to top effective_top_k chunks
            result_chunks = cached_chunks[:effective_top_k]
            
            answer_service = LLMAnswerService()
            with CacheTimer() as llm_summary_timer:
                llm_answer = answer_service.generate_answer(
                    llm_service=embedding_service,
                    llm_model_name=llm_model,
                    query=search_query,
                    chunks=result_chunks,
                    total_results=total_results,
                )

            llm_usage = getattr(embedding_service, "last_llm_usage", None) or {}
            _cache_hit_scores = [c.similarity_percentage for c in result_chunks if c.similarity_percentage]
            _cache_hit_confidence = max(_cache_hit_scores) if _cache_hit_scores else None
# [DRY-RUN]             await emit_llm_answer_token_usage_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 llm_model=llm_model,
# [DRY-RUN]                 prompt_tokens=int(llm_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]                 completion_tokens=int(llm_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]                 total_tokens=int(llm_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]                 total_token_cost=str(float(llm_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]                 latency_ms=round(llm_summary_timer.elapsed_ms),
# [DRY-RUN]                 confidence_score=_cache_hit_confidence,
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
# [DRY-RUN]             await emit_retrieval_llm_summary_generated_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 chunk_count=len(result_chunks),
# [DRY-RUN]                 llm_model=llm_model,
# [DRY-RUN]                 latency_ms=round(llm_summary_timer.elapsed_ms),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            em_otel.record_token_usage(
                purpose="answer_generation",
                model=llm_model,
                prompt_tokens=int(llm_usage.get("prompt_tokens", 0) or 0),
                completion_tokens=int(llm_usage.get("completion_tokens", 0) or 0),
                total_tokens=int(llm_usage.get("total_tokens", 0) or 0),
                cost_usd=float(llm_usage.get("total_cost_usd", 0.0) or 0.0),
                latency_ms=round(llm_summary_timer.elapsed_ms),
                tenant_id=tenant_id,
                user_id=authorization.user_id,
            )
            _span.set_attribute("retrieval.llm_summary.latency_ms", round(llm_summary_timer.elapsed_ms))
            _span.set_attribute("retrieval.llm_summary.model", llm_model)
            _span.set_attribute("retrieval.llm_summary.chunk_count", len(result_chunks))
            _span.set_attribute("retrieval.llm.prompt_tokens", int(llm_usage.get("prompt_tokens", 0) or 0))
            _span.set_attribute("retrieval.llm.completion_tokens", int(llm_usage.get("completion_tokens", 0) or 0))
            _span.set_attribute("retrieval.llm.total_tokens", int(llm_usage.get("total_tokens", 0) or 0))
            _span.set_attribute("retrieval.llm.cost_usd", str(float(llm_usage.get("total_cost_usd", 0.0) or 0.0)))

            # Keep retrieval activity timestamps fresh for purge eligibility.
            if result_chunks:
                ingestion_pairs = list(
                    {
                        (
                            chunk.ingestion_id,
                            getattr(chunk, "version", specified_version),
                        )
                        for chunk in result_chunks
                        if chunk.ingestion_id
                    }
                )
                if ingestion_pairs:
                    background_tasks.add_task(
                        _touch_ingestion_versions_task,
                        tenant_id,
                        classification_context,
                        language,
                        ingestion_pairs,
                    )
            
            logger.info(f"Returning {len(result_chunks)} cached chunks")
            
            # Method One two-phase SA selection (Phase 2) — always runs live, not cached
            selected_sa = None
            sa_plan = []
            if validated_request.method_one_retrieval:
                logger.info("Method One retrieval (cache hit) — running Phase 2 SA selection")
                method_one_service = MethodOneSASelectionService()
                method_one_start = time.perf_counter()
                selected_sa = method_one_service.select_sa(
                    query=search_query,
                    chunks=result_chunks,
                    llm_service=embedding_service,
                    llm_model=llm_model,
                )
                method_one_latency_ms = round((time.perf_counter() - method_one_start) * 1000)
                method_one_usage = getattr(embedding_service, "last_llm_usage", None) or {}
# [DRY-RUN]                 await emit_method_one_sa_token_usage_event(
# [DRY-RUN]                     tenant_id=tenant_id,
# [DRY-RUN]                     trace_id=trace_id,
# [DRY-RUN]                     transaction_id=transaction_id,
# [DRY-RUN]                     llm_model=llm_model,
# [DRY-RUN]                     prompt_tokens=int(method_one_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]                     completion_tokens=int(method_one_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]                     total_tokens=int(method_one_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]                     total_token_cost=str(float(method_one_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]                     latency_ms=method_one_latency_ms,
# [DRY-RUN]                     user_id=authorization.user_id,
# [DRY-RUN]                 )
                em_otel.record_token_usage(
                    purpose="method_one_sa_selection",
                    model=llm_model,
                    prompt_tokens=int(method_one_usage.get("prompt_tokens", 0) or 0),
                    completion_tokens=int(method_one_usage.get("completion_tokens", 0) or 0),
                    total_tokens=int(method_one_usage.get("total_tokens", 0) or 0),
                    cost_usd=float(method_one_usage.get("total_cost_usd", 0.0) or 0.0),
                    latency_ms=method_one_latency_ms,
                    tenant_id=tenant_id,
                    user_id=authorization.user_id,
                )
                _span.set_attribute("retrieval.method_one.llm.latency_ms", method_one_latency_ms)
                _span.set_attribute("retrieval.method_one.llm.total_tokens", int(method_one_usage.get("total_tokens", 0) or 0))
                if selected_sa:
                    sa_plan = get_sa_plan(selected_sa)
                    logger.info("Loaded %d plan steps for SA '%s'", len(sa_plan), selected_sa)

# [DRY-RUN]             await emit_retrieval_completed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 query_hash=query_hash,
# [DRY-RUN]                 result_count=total_results,
# [DRY-RUN]                 total_latency_ms=round((time.perf_counter() - retrieval_started_at) * 1000),
# [DRY-RUN]                 cache_used=True,
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.result_count", total_results)
            _span.set_attribute("retrieval.total_latency_ms", round((time.perf_counter() - retrieval_started_at) * 1000))
            _span.set_attribute("retrieval.cache_used", True)


            return RetrievalResponse(
                search_query=request.search_query,
                chunks=result_chunks,
                total_results=total_results,
                llm_response=llm_answer,
                selected_sa=selected_sa,
                sa_plan=sa_plan,
                    metadata={
                        "ingestion_ids": ingestion_ids,
                        "tenant_id": tenant_id,
                        "classification_context": classification_context,
                        "language": language,
                        "collection_name": collection_name,
                        "retrieval_method": retrieval_method,
                        "default_top_k": default_top_k,
                        "effective_top_k": effective_top_k,
                        "candidate_k": candidate_k,
                        "multiplication_factor": multiplication_factor,
                        "llm_reranked": rerank_chunks_enabled,
                        "cache_hit": True,
                        "cache_lookup_latency_ms": round(cache_lookup_timer.elapsed_ms, 2),
                        "method_one_retrieval": validated_request.method_one_retrieval,
                        "deduplication_enabled": False,  # Cache hit = no dedup needed
                        **({
                            "source_id": source_id,
                            "project_id": source_id
                        } if source_id else {}),
                    },
                )
        
        logger.info(f"Cache miss - performing Milvus retrieval for query: {request.search_query[:50]}...")

# [DRY-RUN]         await emit_retrieval_cache_miss_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             query_hash=query_hash,
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        _span.set_attribute("retrieval.cache.result", "miss")
        _span.set_attribute("retrieval.cache.latency_ms", round(cache_lookup_timer.elapsed_ms))

        # Time the retrieval operation
        failed_step = "vector_search"
        with CacheTimer() as retrieval_timer:
            if retrieval_method == "hybrid":
                bm25_adapter = MilvusBM25SearchAdapter()
                candidates_scored = bm25_adapter.hybrid_search(
                    collection_name=collection_name,
                    query=normalized_query,  
                    query_embedding=query_embedding,  
                    top_k=candidate_k,
                    threshold=similarity_threshold,
                    ingestion_ids=validated_request.ingestion_id,  # Pass list or None
                    specified_version=specified_version,
                )
                score_key = "score"
            elif retrieval_method == "semantic":
                milvus = get_milvus_adapter()
                semantic_candidates = milvus.search_similar_semantic(
                    collection_name=collection_name,
                    query_embedding=query_embedding,
                    tenant_id=tenant_id,
                    top_k=candidate_k,
                    specified_version=specified_version,
                    ingestion_ids=validated_request.ingestion_id,  # Pass list or None
                )
                candidates_scored = [
                    row
                    for row in semantic_candidates
                    if float(row.get("score", 0.0) or 0.0) >= similarity_threshold
                ]
                score_key = "score"
            else:
                raise HTTPException(
                    status_code=400,
                    detail="retrieval method must be one of: semantic, hybrid",
                )

            initial_chunk_results = [build_chunk_result(row, score_key=score_key) for row in candidates_scored]
        
# [DRY-RUN]         await emit_retrieval_vector_search_executed_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             collection_name=collection_name,
# [DRY-RUN]             retrieval_method=retrieval_method,
# [DRY-RUN]             top_k=effective_top_k,
# [DRY-RUN]             result_count=len(initial_chunk_results),
# [DRY-RUN]             latency_ms=round(retrieval_timer.elapsed_ms),
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        _span.set_attribute("retrieval.vector_search.result_count", len(initial_chunk_results))
        _span.set_attribute("retrieval.vector_search.latency_ms", round(retrieval_timer.elapsed_ms))
        _span.set_attribute("retrieval.vector_search.retrieval_method", retrieval_method)
        _span.set_attribute("retrieval.vector_search.top_k", effective_top_k)

        # Apply hybrid deduplication (exact + semantic) to remove duplicate chunks
        original_chunk_count = len(initial_chunk_results)
        logger.info(f"Applying hybrid deduplication to {original_chunk_count} chunks")
        deduplicator = HybridDeduplicator()
        initial_chunk_results, dedup_stats = deduplicator.deduplicate(
            chunks=initial_chunk_results,
            embeddings=None,  # Embeddings extracted from chunks automatically
        )
        total_removed = (
            dedup_stats.get('exact_duplicates_removed', 0) + 
            dedup_stats.get('semantic_duplicates_removed', 0)
        )
# [DRY-RUN]         await emit_retrieval_deduplication_completed_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             input_chunk_count=original_chunk_count,
# [DRY-RUN]             output_chunk_count=len(initial_chunk_results),
# [DRY-RUN]             removed_count=total_removed,
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        _span.set_attribute("retrieval.dedup.input_count", original_chunk_count)
        _span.set_attribute("retrieval.dedup.output_count", len(initial_chunk_results))
        _span.set_attribute("retrieval.dedup.removed_count", total_removed)

        candidate_pool = initial_chunk_results[:candidate_k]



        # Record cache miss with latencies
        metrics_tracker.record_cache_miss(
            cache_lookup_latency_ms=cache_lookup_timer.elapsed_ms,
            retrieval_latency_ms=retrieval_timer.elapsed_ms,
            tenant_id=tenant_id,
        )

  

        rerank_service = LLMRerankService()
        if rerank_chunks_enabled:
            logger.info(
                "Before reranking - candidate pool: %s",
                [chunk.chunk_id for chunk in candidate_pool],
            )
            with CacheTimer() as reranking_timer:
                failed_step = "reranking"
                reranked_candidates = rerank_service.rerank_chunks(
                    llm_service=embedding_service,
                    llm_model_name=llm_model,
                    query=search_query,  # Use original query for reranking (better semantic understanding)
                    chunks=candidate_pool,
                    top_k=len(candidate_pool),
                )
            rerank_usage = getattr(embedding_service, "last_llm_usage", None) or {}
# [DRY-RUN]             await emit_llm_rerank_token_usage_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 llm_model=llm_model,
# [DRY-RUN]                 prompt_tokens=int(rerank_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]                 completion_tokens=int(rerank_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]                 total_tokens=int(rerank_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]                 total_token_cost=str(float(rerank_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]                 latency_ms=round(reranking_timer.elapsed_ms),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            em_otel.record_token_usage(
                purpose="chunk_reranking",
                model=llm_model,
                prompt_tokens=int(rerank_usage.get("prompt_tokens", 0) or 0),
                completion_tokens=int(rerank_usage.get("completion_tokens", 0) or 0),
                total_tokens=int(rerank_usage.get("total_tokens", 0) or 0),
                cost_usd=float(rerank_usage.get("total_cost_usd", 0.0) or 0.0),
                latency_ms=round(reranking_timer.elapsed_ms),
                tenant_id=tenant_id,
                user_id=authorization.user_id,
            )
            # Store reranked results for caching
            results_to_cache = reranked_candidates
            final_chunks = reranked_candidates[:effective_top_k]
            logger.info(
                "After reranking - final chunks: %s", [chunk.chunk_id for chunk in final_chunks]
            )

# [DRY-RUN]             await emit_retrieval_reranking_executed_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 input_chunk_count=len(candidate_pool),
# [DRY-RUN]                 output_chunk_count=len(final_chunks),
# [DRY-RUN]                 latency_ms=round(reranking_timer.elapsed_ms),
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            _span.set_attribute("retrieval.reranking.latency_ms", round(reranking_timer.elapsed_ms))
            _span.set_attribute("retrieval.reranking.input_count", len(candidate_pool))
            _span.set_attribute("retrieval.reranking.output_count", len(final_chunks))
            _span.set_attribute("retrieval.reranking.llm.total_tokens", int(rerank_usage.get("total_tokens", 0) or 0))
        else:
            # Store non-reranked results for caching
            results_to_cache = initial_chunk_results
            final_chunks = initial_chunk_results[:effective_top_k]

        if source_id:
            for chunk in final_chunks:
                if not chunk.source_id:
                    chunk.source_id = source_id

        total_results = len(initial_chunk_results)
        answer_service = LLMAnswerService()
        failed_step = "llm_summary"
        with CacheTimer() as llm_summary_timer:
            llm_answer = answer_service.generate_answer(
                llm_service=embedding_service,
                llm_model_name=llm_model,
                query=search_query,  # Use original query for LLM answer generation (better context)
                chunks=final_chunks,
                total_results=total_results,
            )

        llm_usage = getattr(embedding_service, "last_llm_usage", None) or {}
        _final_scores = [c.similarity_percentage for c in final_chunks if c.similarity_percentage]
        _final_confidence = max(_final_scores) if _final_scores else None
# [DRY-RUN]         await emit_llm_answer_token_usage_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             llm_model=llm_model,
# [DRY-RUN]             prompt_tokens=int(llm_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]             completion_tokens=int(llm_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]             total_tokens=int(llm_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]             total_token_cost=str(float(llm_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]             latency_ms=round(llm_summary_timer.elapsed_ms),
# [DRY-RUN]             confidence_score=_final_confidence,
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        em_otel.record_token_usage(
            purpose="answer_generation",
            model=llm_model,
            prompt_tokens=int(llm_usage.get("prompt_tokens", 0) or 0),
            completion_tokens=int(llm_usage.get("completion_tokens", 0) or 0),
            total_tokens=int(llm_usage.get("total_tokens", 0) or 0),
            cost_usd=float(llm_usage.get("total_cost_usd", 0.0) or 0.0),
            latency_ms=round(llm_summary_timer.elapsed_ms),
            tenant_id=tenant_id,
            user_id=authorization.user_id,
        )

# [DRY-RUN]         await emit_retrieval_llm_summary_generated_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             chunk_count=len(final_chunks),
# [DRY-RUN]             llm_model=llm_model,
# [DRY-RUN]             latency_ms=round(llm_summary_timer.elapsed_ms),
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        _span.set_attribute("retrieval.llm_summary.latency_ms", round(llm_summary_timer.elapsed_ms))
        _span.set_attribute("retrieval.llm_summary.model", llm_model)
        _span.set_attribute("retrieval.llm_summary.chunk_count", len(final_chunks))
        _span.set_attribute("retrieval.llm.prompt_tokens", int(llm_usage.get("prompt_tokens", 0) or 0))
        _span.set_attribute("retrieval.llm.completion_tokens", int(llm_usage.get("completion_tokens", 0) or 0))
        _span.set_attribute("retrieval.llm.total_tokens", int(llm_usage.get("total_tokens", 0) or 0))
        _span.set_attribute("retrieval.llm.cost_usd", str(float(llm_usage.get("total_cost_usd", 0.0) or 0.0)))

        # Method One two-phase SA selection (Phase 2)
        selected_sa = None
        sa_plan = []
        if validated_request.method_one_retrieval:
            logger.info("Method One retrieval — running Phase 2 SA selection")
            method_one_service = MethodOneSASelectionService()
            method_one_start = time.perf_counter()
            selected_sa = method_one_service.select_sa(
                query=search_query,
                chunks=candidate_pool,
                llm_service=embedding_service,
                llm_model=llm_model,
            )
            method_one_latency_ms = round((time.perf_counter() - method_one_start) * 1000)
            method_one_usage = getattr(embedding_service, "last_llm_usage", None) or {}
# [DRY-RUN]             await emit_method_one_sa_token_usage_event(
# [DRY-RUN]                 tenant_id=tenant_id,
# [DRY-RUN]                 trace_id=trace_id,
# [DRY-RUN]                 transaction_id=transaction_id,
# [DRY-RUN]                 llm_model=llm_model,
# [DRY-RUN]                 prompt_tokens=int(method_one_usage.get("prompt_tokens", 0) or 0),
# [DRY-RUN]                 completion_tokens=int(method_one_usage.get("completion_tokens", 0) or 0),
# [DRY-RUN]                 total_tokens=int(method_one_usage.get("total_tokens", 0) or 0),
# [DRY-RUN]                 total_token_cost=str(float(method_one_usage.get("total_cost_usd", 0.0) or 0.0)),
# [DRY-RUN]                 latency_ms=method_one_latency_ms,
# [DRY-RUN]                 user_id=authorization.user_id,
# [DRY-RUN]             )
            em_otel.record_token_usage(
                purpose="method_one_sa_selection",
                model=llm_model,
                prompt_tokens=int(method_one_usage.get("prompt_tokens", 0) or 0),
                completion_tokens=int(method_one_usage.get("completion_tokens", 0) or 0),
                total_tokens=int(method_one_usage.get("total_tokens", 0) or 0),
                cost_usd=float(method_one_usage.get("total_cost_usd", 0.0) or 0.0),
                latency_ms=method_one_latency_ms,
                tenant_id=tenant_id,
                user_id=authorization.user_id,
            )
            _span.set_attribute("retrieval.method_one.llm.latency_ms", method_one_latency_ms)
            _span.set_attribute("retrieval.method_one.llm.total_tokens", int(method_one_usage.get("total_tokens", 0) or 0))
            if selected_sa:
                sa_plan = get_sa_plan(selected_sa)
                logger.info("Loaded %d plan steps for SA '%s'", len(sa_plan), selected_sa)

        if final_chunks:
            ingestion_pairs = list(
                {
                    (
                        chunk.ingestion_id,
                        getattr(chunk, "version", specified_version),
                    )
                    for chunk in final_chunks
                    if chunk.ingestion_id
                }
            )
            if ingestion_pairs:
                background_tasks.add_task(
                    _touch_ingestion_versions_task,
                    tenant_id,
                    classification_context,
                    language,
                    ingestion_pairs,
                )
        
        # Cache the results (post-reranking if enabled) for consistent retrieval behavior
        try:
            failed_step = "cache_store"
            cache_data = [chunk.model_dump() for chunk in results_to_cache]
            cache_success = cache_service.set(cache_key, cache_data)
            if cache_success:
                metrics_tracker.record_cache_set(tenant_id=tenant_id)
                logger.info(f"Cached {len(cache_data)} results (reranked={rerank_chunks_enabled}) for future requests")
            else:
                logger.warning("Failed to cache retrieval results")
        except Exception as cache_error:
            logger.error(f"Error caching results: {cache_error}", exc_info=True)
            metrics_tracker.record_cache_error(tenant_id=tenant_id)

# [DRY-RUN]         await emit_retrieval_completed_event(
# [DRY-RUN]             tenant_id=tenant_id,
# [DRY-RUN]             trace_id=trace_id,
# [DRY-RUN]             transaction_id=transaction_id,
# [DRY-RUN]             query_hash=query_hash,
# [DRY-RUN]             result_count=total_results,
# [DRY-RUN]             total_latency_ms=round((time.perf_counter() - retrieval_started_at) * 1000),
# [DRY-RUN]             cache_used=False,
# [DRY-RUN]             user_id=authorization.user_id,
# [DRY-RUN]         )
        _span.set_attribute("retrieval.result_count", total_results)
        _span.set_attribute("retrieval.total_latency_ms", round((time.perf_counter() - retrieval_started_at) * 1000))
        _span.set_attribute("retrieval.cache_used", False)

        return RetrievalResponse(
            search_query=search_query,
            chunks=final_chunks,
            total_results=total_results,
            llm_response=llm_answer,
            selected_sa=selected_sa,
            sa_plan=sa_plan,
            metadata={
                "ingestion_ids": ingestion_ids,  # Now a list or None
                "tenant_id": tenant_id,
                "classification_context": classification_context,
                "language": language,
                "collection_name": collection_name,
                "retrieval_method": retrieval_method,
                "default_top_k": default_top_k,
                "effective_top_k": effective_top_k,
                "candidate_k": candidate_k,
                "multiplication_factor": multiplication_factor,
                "llm_reranked": rerank_chunks_enabled,
                "cache_hit": False,
                "cache_lookup_latency_ms": round(cache_lookup_timer.elapsed_ms, 2),
                "retrieval_latency_ms": round(retrieval_timer.elapsed_ms, 2),
                "method_one_retrieval": validated_request.method_one_retrieval,
                "deduplication_stats": dedup_stats,  # Include deduplication statistics
                **({"source_id": source_id, "project_id": source_id} if source_id else {}),
            },
        )

    except HTTPException as he:
        if (
            not tenant_config_not_found_emitted
            and he.status_code == 404
            and "Tenant configuration not found" in str(he.detail)
        ):
            await _emit_tenant_config_not_found_event(
                tenant_id=headers.get("tenant_id", "unknown-tenant"),
                classification_context=headers.get("classification_context", "unknown"),
                language=headers.get("language", "unknown"),
                trace_id=headers.get("trace_id") or str(uuid.uuid4()),
                transaction_id=headers.get("transaction_id"),
            )
        raise
    except Exception as e:
# [DRY-RUN]         await emit_retrieval_failed_event(
# [DRY-RUN]             tenant_id=locals().get("tenant_id", headers.get("tenant_id", "unknown-tenant")),
# [DRY-RUN]             trace_id=locals().get("trace_id", headers.get("trace_id") or str(uuid.uuid4())),
# [DRY-RUN]             transaction_id=locals().get("transaction_id", headers.get("transaction_id")),
# [DRY-RUN]             query_hash=locals().get("query_hash", "unknown"),
# [DRY-RUN]             failed_step=locals().get("failed_step", "unknown"),
# [DRY-RUN]             error=str(e),
# [DRY-RUN]             user_id=getattr(authorization, "user_id", None),
# [DRY-RUN]         )
        _span.set_attribute("retrieval.failed_step", locals().get("failed_step", "unknown"))
        logger.error(f"Error in retrieve_documents: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# Project Endpoints
# ============================================================


@app.post(
    "/v1/projects/init",
    response_model=ProjectInitResponse,
    responses=PROJECT_INIT_RESPONSES,
    status_code=201,
)
async def initialize_project(
    request: ProjectInitRequest,
    authorization: TokenClaims = Depends(get_token_claims),
    tenant_id: str = Header(..., alias="tenant-id", description="Tenant ID (e.g., EMtenant1)"),
    classification_context: str = Header(
        ..., alias="classification-context", description="Classification context (e.g., SOP, RFP)"
    ),
    language: str = Header(..., description="Language code (e.g., EN)"),
    trace_id: str | None = Header(
        None, alias="trace-id", description="Trace ID for request tracking"
    ),
    x_product_caller: str | None = Header(
        None, alias="x-productCaller", description="Product caller identifier (optional)"
    ),
    x_transaction_id: str | None = Header(
        None, alias="x-transactionId", description="Transaction ID (optional)"
    ),
):
    """
    Initialize a new project with a dedicated Milvus vector collection.

    This endpoint provisions an isolated enterprise memory space for a project and enforces
    referential integrity. The (tenant-id, classification-context) pair must exist
    in em_tenant_configs before a project can be created.

    Processing flow:
    1. Validates that (tenant-id, classification-context) exists in em_tenant_configs
    2. Checks for duplicate projects (same name + tenant + context + language)
    3. Generates a unique project_id and Milvus collection name
    4. Creates a dedicated Milvus collection for the project
    5. Persists project metadata to PostgreSQL
    6. If the DB insert fails after Milvus creation, the orphaned collection is automatically rolled back (dropped)

    Classification context and language are taken from headers.

    Error responses:
    - 400: Missing required fields or invalid input
    - 404: Tenant configuration not found. Register the tenant in em_tenant_configs first.
    - 409: Duplicate project with identical name, tenant, context, and language already exists.
    - 422: (tenant_id, classification_context) violates the foreign key constraint on the em_projects table.
    - 500: Milvus collection creation failed or unexpected database error.
    """
    try:
        # Validate header parameters
        tenant_id = InputValidator.validate_tenant_id(tenant_id)
        classification_context = InputValidator.validate_classification_context(
            classification_context
        )
        language = InputValidator.validate_language(language)

        # Validate optional headers
        trace_id = InputValidator.validate_trace_id(trace_id) if trace_id else None
        x_product_caller = InputValidator.validate_product_caller(x_product_caller)
        x_transaction_id = (
            InputValidator.validate_optional_identifier(x_transaction_id, "x-transactionId")
            if x_transaction_id
            else None
        )
        project_service = ProjectService()
        try:
            response = await project_service.initialize_project(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                request=request,
                trace_id=trace_id,
            )
            return response
        finally:
            project_service.close()

    except ProjectInitRollbackError as pe:
        error_msg = str(pe)
        logger.error(f"Project init duplicate with rollback: {error_msg}")
        raise HTTPException(
            status_code=409,
            detail={
                "message": error_msg,
                "rollback_triggered": True,
                "milvus_collection_name": pe.milvus_collection_name,
            },
        )
    except ValueError as ve:
        error_msg = str(ve)
        # Distinguish FK / tenant-not-found errors (422) from duplicate project errors (409)
        if "does not exist in em_tenant_configs" in error_msg:
            await _emit_tenant_config_not_found_event(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                trace_id=trace_id or str(uuid.uuid4()),
                transaction_id=x_transaction_id,
            )
            logger.error(f"FK violation in project init: {error_msg}")
            raise HTTPException(status_code=422, detail=error_msg)
        logger.error(f"Duplicate project error in project init: {error_msg}")
        raise HTTPException(status_code=409, detail=error_msg)
    except ProjectInitRuntimeRollbackError as pre:
        error_msg = str(pre)
        logger.error(f"Project init failure with rollback: {error_msg}")
        raise HTTPException(
            status_code=500,
            detail={
                "message": error_msg,
                "rollback_triggered": True,
                "milvus_collection_name": pre.milvus_collection_name,
            },
        )
    except RuntimeError as re:
        logger.error(f"Runtime error in project init: {re!s}")
        raise HTTPException(status_code=500, detail=str(re))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in initialize_project: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}")


# Redis Endpoints (for testing and monitoring purposes)

@app.get("/metrics/cache")
async def cache_metrics(
    authorization: TokenClaims = Depends(get_token_claims),
    tenant_id: Optional[str] = Header(None, alias="tenant-id", description="Optional tenant ID for tenant-specific metrics"),
    trace_id: str | None = Header(
        None, alias="trace-id", description="Trace ID for request tracking"
    ),
    x_product_caller: str | None = Header(
        None, alias="x-productCaller", description="Product caller identifier (optional)"
    ),
    x_transaction_id: str | None = Header(
        None, alias="x-transactionId", description="Transaction ID (optional)"
    ),
):
    """
    Cache metrics endpoint
    
    Returns performance metrics for the cache including:
    - Cache hit rate
    - Cache miss rate
    - Average latencies
    - Operation counts
    
    If tenant_id header is provided, returns tenant-specific metrics.
    Otherwise, returns global metrics for all tenants.
    
    These metrics are useful for monitoring cache effectiveness and
    tuning cache configuration.
    """
    try:
        # Validate optional headers
        if tenant_id:
            tenant_id = InputValidator.validate_tenant_id(tenant_id)
        
        trace_id = InputValidator.validate_trace_id(trace_id) if trace_id else None
        x_product_caller = InputValidator.validate_product_caller(x_product_caller)
        x_transaction_id = (
            InputValidator.validate_optional_identifier(x_transaction_id, "x-transactionId")
            if x_transaction_id
            else None
        )
        
        metrics_tracker = get_cache_metrics_tracker()
        
        if tenant_id:
            # Get tenant-specific metrics
            metrics = metrics_tracker.get_tenant_metrics(tenant_id)
            scope = f"tenant: {tenant_id}"
        else:
            # Get global metrics
            metrics = metrics_tracker.get_metrics()
            scope = "global (all tenants)"
        
        return {
            "service": "Redis Cache Metrics",
            "timestamp": datetime.utcnow().isoformat(),
            "scope": scope,
            "metrics": metrics,
        }
    except HTTPException:
        # Preserve HTTPException status codes (e.g., validation 4xx) by re-raising them
        raise
    except Exception as e:
        logger.error(f"Error retrieving cache metrics: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve cache metrics: {str(e)}"
        )
    

@app.post("/metrics/cache/reset")
async def reset_cache_metrics(
    authorization: TokenClaims = Depends(get_token_claims),
    tenant_id: Optional[str] = Header(None, alias="tenant-id", description="Optional tenant ID to reset tenant-specific metrics"),
    trace_id: str | None = Header(
        None, alias="trace-id", description="Trace ID for request tracking"
    ),
    x_product_caller: str | None = Header(
        None, alias="x-productCaller", description="Product caller identifier (optional)"
    ),
    x_transaction_id: str | None = Header(
        None, alias="x-transactionId", description="Transaction ID (optional)"
    ),
):
    """
    Reset cache metrics
    
    If tenant_id header is provided, resets only that tenant's metrics.
    Otherwise, resets all global metrics.
    
    Useful for testing or starting fresh measurement periods.
    """
    try:
        # Validate optional headers
        if tenant_id:
            tenant_id = InputValidator.validate_tenant_id(tenant_id)
        
        trace_id = InputValidator.validate_trace_id(trace_id) if trace_id else None
        x_product_caller = InputValidator.validate_product_caller(x_product_caller)
        x_transaction_id = (
            InputValidator.validate_optional_identifier(x_transaction_id, "x-transactionId")
            if x_transaction_id
            else None
        )
        
        metrics_tracker = get_cache_metrics_tracker()
        
        if tenant_id:
            metrics_tracker.reset_tenant_metrics(tenant_id)
            scope = f"tenant: {tenant_id}"
        else:
            metrics_tracker.reset_metrics()
            scope = "global (all tenants)"
        
        return {
            "service": "Redis Cache Metrics",
            "timestamp": datetime.utcnow().isoformat(),
            "status": "reset_successful",
            "scope": scope,
            "message": f"Cache metrics have been reset for {scope}",
        }
    except HTTPException:
        # Preserve HTTPException status codes (e.g., validation 4xx) by re-raising them
        raise
    except Exception as e:
        logger.error(f"Error resetting cache metrics: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to reset cache metrics: {str(e)}"
        )



if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
