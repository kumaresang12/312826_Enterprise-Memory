"""
Ingestion Service with Version Control and Dynamic Table Support
Orchestrates the entire ingestion process
"""

import logging
import os
import uuid
from datetime import datetime

from src.reinvention_ai_enterprise_memory.core.processors import (
    ETLProcessor,
    LiteLLMEmbeddingService,
)
from src.reinvention_ai_enterprise_memory.core.vectorstores import (
    VectorStoreFactory,
)
from src.reinvention_ai_enterprise_memory.models.ingestion import (
    DocumentInfo,
    IngestionResponse,
    IngestionStatus,
)
from src.reinvention_ai_enterprise_memory.repositories.ingestion_repository import (
    IngestionRepository,
)
from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
    TenantConfigRepository,
)
from src.reinvention_ai_enterprise_memory.utils.litellm_team_info import LiteLLMTeamInfo

logger = logging.getLogger(__name__)


class IngestionService:
    """Service to handle document ingestion workflow with dynamic tables"""

    def __init__(self):
        self.tenant_repo = TenantConfigRepository()
        self.ingestion_repo = IngestionRepository()

    @staticmethod
    def _normalize_ingestion_status(raw_status: str | None) -> str:
        """Normalize persisted status values to API-supported enum values."""
        normalized = (raw_status or IngestionStatus.PENDING.value).upper()
        status_map = {
            "PROCESSING": IngestionStatus.PENDING.value,
            "SUCCESS": IngestionStatus.COMPLETED.value,
            "ERROR": IngestionStatus.FAILED.value,
            "PENDING": IngestionStatus.PENDING.value,
            "COMPLETED": IngestionStatus.COMPLETED.value,
            "FAILED": IngestionStatus.FAILED.value,
        }
        return status_map.get(normalized, IngestionStatus.PENDING.value)

    async def create_ingestion_record(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        trace_id: str,
        filename: str,
        source_id: str | None = None,
        existing_ingestion_id: str | None = None,
    ) -> tuple[IngestionResponse, str, int, str]:
        """
        Create initial ingestion record with version control in dynamic table

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code (e.g., 'EN')
            trace_id: Trace ID
            filename: File name
            source_id: Optional source/use case identifier
            existing_ingestion_id: If provided, creates new version of existing document

        Returns:
            Tuple of (IngestionResponse, ingestion_id, version, ingested_chunks_id)
        """
        try:
            # Determine if this is an amendment or new ingestion
            if existing_ingestion_id:
                ingestion_id = existing_ingestion_id
                logger.info(f"Creating amendment for ingestion_id: {ingestion_id}")
            else:
                ingestion_id = str(uuid.uuid4())
                logger.info(f"Creating new ingestion_id: {ingestion_id}")

            # Create ingestion record in dynamic table
            success, version, returned_ingestion_id = self.ingestion_repo.create_ingestion(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                trace_id=trace_id,
                source_id=source_id,
                file_name=filename,
                is_amendment=(existing_ingestion_id is not None),
            )

            if not success:
                raise Exception("Failed to create ingestion record")

            created_timestamp = datetime.utcnow()
            response = IngestionResponse(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                status=IngestionStatus.PENDING,
                message=f"Ingestion record created (version {version}) in {tenant_id}_{classification_context}_{language}_Ingestions",
                trace_id=trace_id,
                created_at=created_timestamp.isoformat(),
                updated_at=created_timestamp.isoformat(),
                completed_at=None,
                filename=filename,
                file_size=None,
                total_chunks=None,
                batch_info=None,
                metadata={
                    "version": version,
                    "is_latest": True,
                    "trace_id": trace_id,
                },
            )

            return response, ingestion_id, version, returned_ingestion_id

        except Exception as e:
            logger.error(f"Error creating ingestion record: {e!s}", exc_info=True)
            raise

    async def _ensure_tenant_team(self, tenant_id: str, tenant_config) -> tuple[str, str]:
        """
        Ensure tenant has a LiteLLM team for isolation
        Creates team and generates API key if needed
        Stores team_id and team_key in tenant config

        Args:
            tenant_id: Tenant identifier
            tenant_config: Tenant configuration object

        Returns:
            Tuple of (team_id, team_key)
        """
        try:
            # If team_id already exists, return both team_id and key
            if hasattr(tenant_config, "litellm_team_id") and tenant_config.litellm_team_id:
                team_id = tenant_config.litellm_team_id
                team_key = (
                    tenant_config.litellm_team_key
                    if hasattr(tenant_config, "litellm_team_key")
                    else None
                )
                logger.info(f"Using existing LiteLLM team for tenant {tenant_id}: {team_id}")
                return team_id, team_key

            # Get LiteLLM proxy URL and API key
            proxy_url = tenant_config.litellm_proxy_url or os.getenv("LITELLM_PROXY_URL")
            api_key = tenant_config.litellm_api_key or os.getenv("LITELLM_API_KEY")

            if not api_key:
                logger.warning(
                    f"No LiteLLM API key found for tenant {tenant_id}, using tenant_id as team_id"
                )
                return tenant_id

            # Initialize team service
            team_service = LiteLLMTeamInfo(proxy_url=proxy_url, api_key=api_key)
            logger.info(f"Initialized LiteLLM team service with proxy: {proxy_url}")

            # Verify connection to LiteLLM proxy
            if not team_service.verify_connection():
                logger.error(f"Failed to connect to LiteLLM proxy at {proxy_url}")
                logger.warning(f"Proceeding without team creation for {tenant_id}")
                return tenant_id, None

            # Check if team exists, create if not
            logger.info(f"Checking if team already exists for tenant {tenant_id}")
            team_info = team_service.get_team_info(tenant_id)

            if team_info:
                logger.info(f"LiteLLM team already exists for tenant {tenant_id}")
                team_id = tenant_id
            else:
                # Create new team
                logger.info(f"Creating new LiteLLM team for tenant {tenant_id}")
                logger.debug(
                    f"Team creation details: team_alias=team-{tenant_id}, metadata={{'tenant_id': '{tenant_id}'}}"
                )
                result = team_service.create_team(
                    tenant_id=tenant_id,
                    team_alias=f"team-{tenant_id}",
                    metadata={"tenant_id": tenant_id},
                )
                logger.debug(f"Team creation result: {result}")

                if not result:
                    logger.warning(
                        f"Failed to create LiteLLM team for {tenant_id}, using tenant_id as team_id"
                    )
                    team_id = tenant_id
                else:
                    team_id = result.get("team_id", tenant_id)
                    logger.info(f"Successfully created LiteLLM team {team_id}")

            # Generate API key for team if not already exists
            team_key = None
            if not (hasattr(tenant_config, "litellm_team_key") and tenant_config.litellm_team_key):
                logger.info(f"Generating API key for team {team_id}")
                key_result = team_service.generate_team_key(
                    team_id=team_id,
                    key_alias=f"key-{tenant_id}",
                    metadata={"tenant_id": tenant_id, "purpose": "embedding_generation"},
                )

                if key_result and "key" in key_result:
                    team_key = key_result["key"]
                    logger.info(f"Successfully generated API key for team {team_id}")
                else:
                    logger.warning(f"Failed to generate key for team {team_id}")
            else:
                team_key = tenant_config.litellm_team_key
                logger.info(f"Using existing API key for team {team_id}")

            # Update tenant config with team_id and team_key
            if hasattr(tenant_config, "litellm_team_id"):
                tenant_config.litellm_team_id = team_id
            if hasattr(tenant_config, "litellm_team_key") and team_key:
                tenant_config.litellm_team_key = team_key

            # Persist the update
            self.tenant_repo.update_tenant_config(tenant_id, tenant_config)

            return team_id, team_key

        except Exception as e:
            logger.error(f"Error ensuring tenant team for {tenant_id}: {e!s}", exc_info=True)
            # Fallback to using tenant_id as team_id
            return tenant_id, None

    async def get_ingestion_status(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        version: int | None = None,
    ) -> IngestionResponse | None:
        """
        Get ingestion status from database - supports both upload-level ingestion_id and individual document_id

        Args:
            ingestion_id: Ingestion/upload identifier (or legacy document_id)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            version: Specific version (None for latest)

        Returns:
            Unified IngestionResponse with documents list
        """
        try:
            # Query database by source_id (upload ingestion_id)
            rows = self.ingestion_repo.get_documents_by_ingestion_id(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
            )

            if rows:
                # Found documents grouped by upload ingestion_id
                logger.info(f"✅ Found {len(rows)} documents for ingestion: {ingestion_id}")

                # Get source_id from first row (all documents in batch share same source_id)
                source_id = rows[0].get("source_id") if rows else None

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
                    except Exception as e:
                        logger.warning(f"Failed to resolve collection name: {e}")

                documents = []
                for row in rows:
                    version = row.get("version", 0)
                    normalized_status = self._normalize_ingestion_status(row.get("status"))
                    
                    documents.append(
                        DocumentInfo(
                            document_id=row["document_id"],
                            filename=row["file_name"],
                            file_size=row.get("file_size", 0),
                            status=normalized_status,
                            version=version,
                            is_latest=row.get("is_latest", True),
                            source_id=row.get("source_id"),
                            collection_name=collection_name,
                            minio_path=row.get("minio_path"), 
                            kafka_published=row.get("kafka_published", False),  
                            chunks_count=row.get("total_chunks"),
                            error_message=row.get("error_message"),
                        )
                    )

                # Calculate stats
                completed = sum(1 for doc in documents if doc.status == "COMPLETED")
                failed = sum(1 for doc in documents if doc.status == "FAILED")

                # Calculate batch-level status
                from src.reinvention_ai_enterprise_memory.models.ingestion import (
                    calculate_batch_status,
                )

                batch_status = calculate_batch_status(documents)

                return IngestionResponse(
                    ingestion_id=ingestion_id,
                    ingestion_status=batch_status,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    source_id=source_id,
                    collection_name=collection_name,
                    total_documents=len(documents),
                    successful_uploads=completed,
                    failed_uploads=failed,
                    documents=documents,
                    created_at=rows[0]["created_timestamp"].isoformat()
                    if rows[0].get("created_timestamp")
                    else None,
                    message=f"Ingestion with {len(documents)} document(s): {completed} completed, {failed} failed",
                    metadata={},
                )

            # Fallback: Try as individual document_id (legacy compatibility)
            record = self.ingestion_repo.get_ingestion(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                version=version,
            )

            if not record:
                logger.warning(f"⚠️ Ingestion not found: {ingestion_id}")
                return None

            # Build metadata dictionary with all available information
            metadata = {
                "version": record["version"],
                "is_latest": record["is_latest"],
            }

            # Include source_id (project_id) if present — populated when ingestion was
            # created with a project_id via the project flow
            if record.get("source_id"):
                metadata["source_id"] = record["source_id"]

            # Include total_topics if available
            if record.get("total_topics") is not None:
                metadata["total_topics"] = record["total_topics"]

            # Include error_message if available (for failed ingestions)
            if record.get("error_message"):
                metadata["error_message"] = record["error_message"]

            logger.info(f"✅ Found single document (legacy mode): {ingestion_id}")

            # Get source_id and resolve collection_name
            source_id = record.get("source_id")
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
                except Exception as e:
                    logger.warning(f"Failed to resolve collection name: {e}")

            document = DocumentInfo(
                document_id=record["ingestion_id"],
                filename=record["file_name"],
                file_size=record.get("file_size", 0),
                status=self._normalize_ingestion_status(record.get("status")),
                version=record.get("version", 0),
                is_latest=record.get("is_latest", True),
                source_id=source_id,
                collection_name=collection_name,
                minio_path=None,
                kafka_published=False,
                chunks_count=record.get("total_chunks"),
                error_message=record.get("error_message"),
            )

            # Calculate batch-level status for single document
            from src.reinvention_ai_enterprise_memory.models.ingestion import calculate_batch_status

            batch_status = calculate_batch_status([document])

            return IngestionResponse(
                ingestion_id=ingestion_id,
                ingestion_status=batch_status,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=source_id,
                collection_name=collection_name,
                total_documents=1,
                successful_uploads=1
                if self._normalize_ingestion_status(record.get("status"))
                == IngestionStatus.COMPLETED.value
                else 0,
                failed_uploads=1
                if self._normalize_ingestion_status(record.get("status"))
                == IngestionStatus.FAILED.value
                else 0,
                documents=[document],
                created_at=record["created_timestamp"].isoformat(),
                message=(
                    "Legacy document: "
                    f"{self._normalize_ingestion_status(record.get('status'))}"
                ),
                metadata={
                    "version": record["version"],
                    "is_latest": record["is_latest"],
                    "legacy_mode": True,
                },
            )

        except Exception as e:
            logger.error(f"Error getting ingestion status: {e!s}", exc_info=True)
            return None

    async def process_ingestion(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        version: int,
        ingested_chunks_id: str,
        file_path: str,
        file_name: str,
        trace_id: str,
        source_id: str | None = None,
    ) -> bool:
        """
        Process ingestion: Parse, chunk, embed, topic model, store in dynamic tables

        Args:
            ingestion_id: Ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            version: Document version
            ingested_chunks_id: Unique chunks identifier
            file_path: Path to uploaded file
            file_name: Original file name
            trace_id: Trace ID

        Returns:
            True if successful
        """
        try:
            logger.info(
                f"Processing ingestion {ingestion_id} v{version} for table {tenant_id}_{classification_context}_{language}"
            )

            # Get tenant config with classification context
            tenant_config = self.tenant_repo.get_tenant_config(tenant_id, classification_context)
            if not tenant_config:
                raise Exception(
                    f"Tenant {tenant_id} with classification_context {classification_context} not found"
                )

            # Determine chunking strategy with fallback to 'recursive'
            chunking_strategy = getattr(tenant_config, "chunking_strategy", None)
            if not chunking_strategy or chunking_strategy.strip() == "":
                chunking_strategy = "recursive"
                logger.warning(
                    f"No chunking strategy configured for tenant {tenant_id}, classification_context {classification_context}. "
                    f"Falling back to default 'paragraph' strategy. "
                    f"trace_id={trace_id}"
                )

            logger.info(f"Using chunking strategy: {chunking_strategy}")
            # Ensure tenant has a LiteLLM team for isolation
            team_id, team_key = await self._ensure_tenant_team(tenant_id, tenant_config)
            logger.info(f"Using LiteLLM team {team_id} for tenant {tenant_id}")
            # Build chunking parameters from tenant config
            max_chunk_size = getattr(tenant_config, "max_chunk_size", 1000)
            chunking_params = {
                "max_chunk_size": max_chunk_size,
                "chunk_overlap": getattr(tenant_config, "chunk_overlap", 200),
                "paragraphs_per_chunk": getattr(tenant_config, "paragraphs_per_chunk", 3),
                "sentences_per_chunk": getattr(tenant_config, "sentences_per_chunk", 5),
                "min_chunk_size": getattr(tenant_config, "min_chunk_size", 100),
                "similarity_threshold": getattr(
                    tenant_config, "similarity_threshold", 0.3
                ),  # For SemanticChunker
            }
            logger.info(f"Chunking params: {chunking_params}")

            # Step 1: Parse and chunk document (returns List[Dict] with chunk_id, chunk_text)
            etl_processor = ETLProcessor()
            with open(file_path, "rb") as f:
                file_content = f.read()
            chunks = etl_processor.process_document(
                file_content=file_content,
                filename=file_name,
                chunking_strategy=chunking_strategy,
                chunking_params=chunking_params,
            )

            if not chunks:
                raise Exception("No chunks extracted from document")

            logger.info(f"Extracted {len(chunks)} chunks")

            # Step 2: Generate embeddings using LiteLLM Proxy (HTTP-only, decoupled)
            # Use team-specific API key for tenant isolation
            embedding_service = LiteLLMEmbeddingService(
                proxy_url=tenant_config.litellm_proxy_url,
                api_key=team_key,  # Use team-specific key instead of master key
                model=tenant_config.embedding_model_id,
                team_id=team_id,
                embedding_batch_size=tenant_config.embedding_batch_size,
                embedding_max_text_chars=tenant_config.embedding_max_text_chars,
                embedding_request_connect_timeout=tenant_config.embedding_request_connect_timeout,
                embedding_request_read_timeout=tenant_config.embedding_request_read_timeout,
                embedding_request_timeout_retries=tenant_config.embedding_request_timeout_retries,
                llm_request_timeout=tenant_config.litellm_llm_request_timeout,
            )

            chunk_texts = [chunk["chunk_text"] for chunk in chunks]
            # "search_document" signals asymmetric embedding models to optimise vectors
            # for retrieval (as opposed to "search_query" used at query time). Models
            # that don't support this parameter will ignore it — see the retry logic
            # in LiteLLMEmbeddingService.generate_embeddings().
            embeddings = embedding_service.generate_embeddings(texts=chunk_texts, input_type="search_document")

            # Step 3: Add embeddings to chunks (following ReferenceETL pattern)
            for chunk, embedding in zip(chunks, embeddings):
                chunk["chunk_embedding"] = embedding

            logger.info(f"Generated {len(embeddings)} embeddings")

            # Step 4: Topic modeling (following ReferenceETL pattern)
            # TODO: Implement proper topic modeling with BERTopic
            # For now, assign default topic to all chunks
            for i, chunk in enumerate(chunks):
                chunk["topic_id"] = 0  # Use integer 0 for default topic

            total_topics = len(
                set(chunk.get("topic_id") for chunk in chunks if chunk.get("topic_id"))
            )
            logger.info(f"Assigned {total_topics} topics")

            # Step 5: Store in vector store (dynamic table)
            # Following ReferenceETL rds_handler.py pattern
            vector_store = VectorStoreFactory.create_adapter(
                tenant_config.vector_store_type
                if hasattr(tenant_config, "vector_store_type")
                else "postgres"
            )

            # If this is an amendment (version > 0), mark previous chunks as old (no-op for PostgreSQL)
            if version > 0:
                logger.info(f"Marking previous chunks as old for ingestion {ingestion_id}")
                vector_store.mark_previous_chunks_old(
                    ingestion_id=ingestion_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                )

            success = vector_store.store_embeddings(
                ingested_chunks_id=ingested_chunks_id,
                chunks=chunks,  # Now has chunk_id, chunk_text, chunk_embedding, topic_id
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                file_name=file_name,
                version=version,
                ingestion_id=ingestion_id,
                source_id=source_id,  # Pass source_id for collection routing (project flow)
            )

            if not success:
                raise Exception("Failed to store embeddings")

            # Update ingestion status
            self.ingestion_repo.update_status(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                version=version,
                status=IngestionStatus.COMPLETED.value,
                total_chunks=len(chunks),
            )

            logger.info(f"Successfully completed ingestion {ingestion_id} v{version}")
            return True

        except Exception as e:
            logger.error(f"Error processing ingestion: {e!s}", exc_info=True)

            # Update status to failed
            self.ingestion_repo.update_status(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                version=version,
                status=IngestionStatus.FAILED.value,
                error_message=str(e),
            )

            return False

    def close(self):
        """Clean up resources"""
        self.ingestion_repo.close()
        self.tenant_repo.close()
