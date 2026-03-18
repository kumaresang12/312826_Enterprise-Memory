"""
Retrieval Service
Handles vector similarity search and chunk retrieval
"""

import logging
import os

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.core.vectorstores import (
    VectorStoreFactory,
)
from src.reinvention_ai_enterprise_memory.models.retrieval import (
    ChunkResult,
    RetrievalRequest,
    RetrievalResponse,
)
from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
    TenantConfigRepository,
)

logger = logging.getLogger(__name__)


class RetrievalService:
    """Service to handle document retrieval with vector similarity search"""

    def __init__(self):
        self.tenant_repo = TenantConfigRepository()

    async def search(
        self, tenant_id: str, classification_context: str, language: str, request: RetrievalRequest
    ) -> RetrievalResponse:
        """
        Search for similar chunks using vector similarity

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            request: RetrievalRequest with search query and filters

        Returns:
            RetrievalResponse with matching chunks
        """
        try:
            logger.info(
                f"Searching for query: '{request.search_query}' "
                f"in {tenant_id}_{classification_context}_{language}"
            )

            # Step 1: Get tenant config with classification context
            tenant_config = self.tenant_repo.get_tenant_config(tenant_id, classification_context)
            if not tenant_config:
                raise Exception(
                    f"Tenant {tenant_id} with classification_context {classification_context} not found"
                )

            # Step 2: Generate embedding for search query using team-specific API key
            logger.info(
                f"Generating embedding for search query using {tenant_config.embedding_model_id}"
            )

            # Use team-specific API key if available, otherwise fall back to master key
            team_key = (
                tenant_config.litellm_team_key
                if hasattr(tenant_config, "litellm_team_key") and tenant_config.litellm_team_key
                else tenant_config.litellm_api_key
            )
            team_id = (
                tenant_config.litellm_team_id
                if hasattr(tenant_config, "litellm_team_id")
                else tenant_id
            )

            embedding_service = LiteLLMEmbeddingService(
                proxy_url=tenant_config.litellm_proxy_url,
                api_key=team_key,  # Use team-specific key for tenant isolation
                model=tenant_config.embedding_model_id,
                team_id=team_id,
                embedding_batch_size=tenant_config.embedding_batch_size,
                embedding_max_text_chars=tenant_config.embedding_max_text_chars,
                embedding_request_connect_timeout=tenant_config.embedding_request_connect_timeout,
                embedding_request_read_timeout=tenant_config.embedding_request_read_timeout,
                embedding_request_timeout_retries=tenant_config.embedding_request_timeout_retries,
                llm_request_timeout=tenant_config.litellm_llm_request_timeout,
            )

            query_embedding = embedding_service.generate_embedding(request.search_query)
            logger.info(f"Generated query embedding: {len(query_embedding)} dimensions")

            # Step 3: Get vector store adapter from environment variable
            vector_store_type = os.getenv("VECTOR_STORE_TYPE")
            logger.info(f"Creating vector store adapter for type: {vector_store_type}")
            vector_store = VectorStoreFactory.create_adapter(vector_store_type)
            logger.info(f"Created adapter: {type(vector_store).__name__}")

            # Step 4: Calculate pagination
            # Total rows to fetch (all rows up to current page)
            max_rows = request.chunk_limit * request.next_token

            # Step 5: Convert similarity percentage to threshold (0.0 to 1.0)
            threshold = request.filter_criteria.similarity_percentage / 100.0

            # Step 6: Get source_id filter if provided
            source_id_filter = (
                request.filter_criteria.source_id if request.filter_criteria else None
            )

            logger.info(
                f"Searching with threshold: {threshold} "
                f"(similarity >= {request.filter_criteria.similarity_percentage}%), "
                f"max_rows: {max_rows}, page: {request.next_token}, "
                f"source_id_filter: {source_id_filter}"
            )

            # Step 7: Perform similarity search
            chunks_data = vector_store.search_similar_chunks(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                query_embedding=query_embedding,
                limit=max_rows,
                threshold=threshold,
                source_id=source_id_filter,
                version=request.version if request.version is not None else -1,
            )

            logger.info(f"Found {len(chunks_data)} chunks with similarity >= {threshold}")

            # Step 7: Apply pagination (slice results for current page)
            start_idx = (request.next_token - 1) * request.chunk_limit
            end_idx = start_idx + request.chunk_limit
            paginated_chunks = chunks_data[start_idx:end_idx]

            # Step 8: Convert to ChunkResult models
            chunk_results = []
            for chunk in paginated_chunks:
                chunk_results.append(
                    ChunkResult(
                        chunk_id=chunk["chunk_id"],
                        chunk_text=chunk["chunk_text"],
                        file_name=chunk["file_name"],
                        source_id=chunk.get("source_id"),
                        page_number=chunk.get("page_number"),
                        topic_id=chunk.get("topic_id"),
                        topic_name=chunk.get("topic_name"),
                        cosine_similarity=chunk["cosine_similarity"],
                        similarity_percentage=chunk["cosine_similarity"] * 100,
                        version=chunk["version"],
                        ingestion_id=chunk["ingested_chunks_id"].split("_v")[
                            0
                        ],  # Extract ingestion_id
                    )
                )

            # Step 9: Calculate total pages
            total_pages = (len(chunks_data) + request.chunk_limit - 1) // request.chunk_limit

            # Step 10: Build response
            response = RetrievalResponse(
                search_query=request.search_query,
                total_results=len(chunks_data),
                current_page=request.next_token,
                chunks_per_page=request.chunk_limit,
                total_pages=total_pages,
                chunks=chunk_results,
                metadata={
                    "tenant_id": tenant_id,
                    "classification_context": classification_context,
                    "language": language,
                    "embedding_model": tenant_config.embedding_model_id,
                    "similarity_threshold": request.filter_criteria.similarity_percentage,
                },
            )

            logger.info(
                f"Retrieval complete: {len(chunk_results)} chunks returned "
                f"(page {request.next_token}/{total_pages})"
            )

            return response

        except Exception as e:
            logger.error(f"Error in retrieval search: {e!s}", exc_info=True)
            raise

    def close(self):
        """Clean up resources"""
        self.tenant_repo.close()
