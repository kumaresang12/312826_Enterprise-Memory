"""
Ingestion Orchestrator - Manages document ingestion pipeline
Integrates MinIO, Kafka, Redis, Milvus, and PostgreSQL for complete ingestion flow
Minimal changes to existing code - works alongside current implementation
"""

import io
import logging
import os
from datetime import datetime
from typing import Any

from src.reinvention_ai_enterprise_memory.core.adapters import (
    get_kafka_producer,
    get_milvus_adapter,
    get_minio_adapter,
    get_postgres_raw_adapter,
    get_redis_adapter,
)
from src.reinvention_ai_enterprise_memory.core.chunkers import ChunkerFactory
from src.reinvention_ai_enterprise_memory.core.processors import (
    DocumentProcessor,
    LiteLLMEmbeddingService,
)

logger = logging.getLogger(__name__)


class IngestionOrchestrator:
    """
    Orchestrates the complete document ingestion pipeline
    - Stores files in MinIO
    - Emits Kafka events for async processing
    - Caches metadata in Redis
    - Stores raw text in PostgreSQL
    - Generates embeddings and stores in Milvus
    """

    def __init__(self):
        self.minio = get_minio_adapter()
        self.kafka_producer = get_kafka_producer()
        self.redis = get_redis_adapter()
        self.postgres = get_postgres_raw_adapter()
        self.milvus = get_milvus_adapter()
        self.embedding_service = LiteLLMEmbeddingService()

    @staticmethod
    def _resolve_non_project_embedding_dimension() -> int:
        raw_value = os.getenv("EMBEDDING_DIMENSIONS") or os.getenv("LITELLM_EMBEDDING_DIMENSIONS")
        if raw_value is None:
            return 1024
        try:
            parsed = int(raw_value)
        except ValueError:
            logger.warning(
                "Invalid EMBEDDING_DIMENSIONS value '%s'; defaulting to 1024",
                raw_value,
            )
            return 1024
        if parsed <= 0:
            logger.warning(
                "Non-positive EMBEDDING_DIMENSIONS value '%s'; defaulting to 1024",
                raw_value,
            )
            return 1024
        return parsed

    def upload_document_to_backend(
        self,
        file_data: bytes,
        filename: str,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        source_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Step 1: Upload document to backend storage (MinIO)

        Args:
            file_data: File content as bytes
            filename: Original filename
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            source_id: Source/use case identifier
            metadata: Additional metadata

        Returns:
            Upload result with MinIO path
        """
        try:
            # Create MinIO path: tenant_id/classification_context/language/ingestion_id/filename
            minio_path = (
                f"{tenant_id}/{classification_context}/{language}/{ingestion_id}/{filename}"
            )

            # Upload to MinIO
            bucket = "enterprise-memory-documents"
            file_stream = io.BytesIO(file_data)

            success = self.minio.upload_document(
                bucket=bucket,
                object_name=minio_path,
                file_data=file_stream,
                file_size=len(file_data),
                content_type="application/pdf",  # Can be dynamic based on file type
            )

            if not success:
                raise Exception("Failed to upload to MinIO")

            logger.info(f"Document uploaded to MinIO: {minio_path}")

            return {
                "success": True,
                "minio_path": minio_path,
                "bucket": bucket,
                "file_size": len(file_data),
            }

        except Exception as e:
            logger.error(f"Failed to upload document to backend: {e}")
            return {"success": False, "error": str(e)}

    def emit_ingestion_event(
        self,
        ingestion_id: str,
        tenant_id: str,
        minio_path: str,
        filename: str,
        file_size: int,
        classification_context: str,
        language: str,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """
        Step 2: Emit Kafka event for async processing

        Args:
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            minio_path: Path in MinIO
            filename: Original filename
            file_size: File size in bytes
            classification_context: Classification context
            language: Language code
            metadata: Additional metadata

        Returns:
            Success status
        """
        try:
            success = self.kafka_producer.publish_ingestion_event(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                minio_path=minio_path,
                filename=filename,
                file_size=file_size,
                classification_context=classification_context,
                language=language,
                metadata=metadata,
            )

            if success:
                logger.info(f"Kafka event emitted: {ingestion_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to emit Kafka event: {e}")
            return False

    def cache_ingestion_metadata(
        self,
        ingestion_id: str,
        tenant_id: str,
        filename: str,
        file_size: int,
        minio_path: str,
        classification_context: str,
        language: str,
        ttl_seconds: int = 86400,  # 24 hours
    ) -> bool:
        """
        Step 3: Cache ingestion metadata in Redis

        Args:
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            filename: Original filename
            file_size: File size in bytes
            minio_path: Path in MinIO
            classification_context: Classification context
            language: Language code
            ttl_seconds: Cache TTL in seconds

        Returns:
            Success status
        """
        try:
            metadata = {
                "ingestion_id": ingestion_id,
                "tenant_id": tenant_id,
                "filename": filename,
                "file_size": file_size,
                "minio_path": minio_path,
                "classification_context": classification_context,
                "language": language,
                "status": "PENDING",
                "created_at": datetime.utcnow().isoformat(),
            }

            # Cache in Redis
            redis_key = f"ingestion:{ingestion_id}"
            success = self.redis.set(redis_key, metadata, ttl=ttl_seconds)

            if success:
                logger.info(f"Cached ingestion metadata: {ingestion_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to cache ingestion metadata: {e}")
            return False

    def process_document_sync(
        self,
        file_data: bytes,
        filename: str,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        chunking_strategy: str = "recursive",
    ) -> dict[str, Any]:
        """
        Step 4: Process document synchronously (can be called by Kafka consumer or directly)
        Extracts text, chunks it, generates embeddings

        Args:
            file_data: File content as bytes
            filename: Original filename
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            chunking_strategy: Text chunking strategy

        Returns:
            Processing result with chunks and embeddings
        """
        try:
            # Extract text from document
            raw_text = DocumentProcessor.read_document_from_bytes(file_data, filename)
            logger.info(f"Extracted text: {len(raw_text)} characters")

            # Chunk the text
            chunker = ChunkerFactory.get_chunker(chunking_strategy)
            chunks = chunker.chunk(raw_text)
            logger.info(f"Created {len(chunks)} chunks")

            # Generate embeddings for each chunk
            embeddings_data = []
            for chunk_idx, chunk_text in enumerate(chunks):
                # "search_document" for asymmetric embedding — see LiteLLMEmbeddingService.generate_embeddings()
                embedding = self.embedding_service.generate_embedding(chunk_text, input_type="search_document")

                embeddings_data.append(
                    {
                        "ingestion_id": ingestion_id,
                        "tenant_id": tenant_id,
                        "chunk_id": chunk_idx,
                        "embedding": embedding,
                        "text": chunk_text,
                        "metadata": {
                            "filename": filename,
                            "classification_context": classification_context,
                            "language": language,
                            "chunk_index": chunk_idx,
                            "total_chunks": len(chunks),
                        },
                    }
                )

            logger.info(f"Generated {len(embeddings_data)} embeddings")

            return {
                "success": True,
                "raw_text": raw_text,
                "chunks": chunks,
                "embeddings_data": embeddings_data,
                "total_chunks": len(chunks),
            }

        except Exception as e:
            logger.error(f"Failed to process document: {e}")
            return {"success": False, "error": str(e)}

    def store_embeddings_to_milvus(
        self,
        collection_name: str,
        embeddings_data: list[dict[str, Any]],
        create_if_missing: bool = True,
    ) -> bool:
        """
        Step 5: Store embeddings in Milvus vector store

        Args:
            collection_name: Milvus collection name (tenant_context_language_embeddings)
            embeddings_data: List of embedding records
            create_if_missing: Create collection if it doesn't exist

        Returns:
            Success status
        """
        try:
            # Create collection if needed
            if create_if_missing:
                expected_dimension = self._resolve_non_project_embedding_dimension()
                first_embedding = next(
                    (record["embedding"] for record in embeddings_data if "embedding" in record),
                    None,
                )
                if first_embedding is None:
                    raise ValueError("No embeddings found in data — cannot determine collection dimension")
                actual_dimension = len(first_embedding)
                if actual_dimension != expected_dimension:
                    raise ValueError(
                        f"Embedding dimension mismatch for {collection_name}: "
                        f"expected={expected_dimension}, actual={actual_dimension}"
                    )
                collection_ok = self.milvus.create_collection(
                    collection_name=collection_name,
                    dimension=expected_dimension,
                    description=f"Embeddings collection: {collection_name}",
                )
                if not collection_ok:
                    raise RuntimeError(
                        f"Collection creation/validation failed for {collection_name} "
                        f"(dim={expected_dimension})"
                    )

            # Insert embeddings
            success = self.milvus.insert_embeddings(
                collection_name=collection_name, embeddings_data=embeddings_data
            )

            if success:
                logger.info(f"Stored {len(embeddings_data)} embeddings in Milvus")

            return success

        except Exception as e:
            logger.error(f"Failed to store embeddings in Milvus: {e}")
            return False

    def store_raw_data_to_postgres(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        filename: str,
        file_size: int,
        raw_text: str,
        minio_path: str,
        source_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """
        Step 6: Store raw text and metadata in PostgreSQL for long-term access

        Args:
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            filename: Original filename
            file_size: File size in bytes
            raw_text: Full raw text content
            minio_path: Path in MinIO
            source_id: Source/use case identifier
            metadata: Additional metadata

        Returns:
            Success status
        """
        try:
            # Ensure tables exist
            self.postgres.create_raw_documents_table()

            # Store raw document
            success = self.postgres.store_raw_document(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                filename=filename,
                file_size=file_size,
                raw_text=raw_text,
                minio_path=minio_path,
                source_id=source_id,
                metadata=metadata,
            )

            if success:
                logger.info(f"Stored raw document in PostgreSQL: {ingestion_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to store raw data in PostgreSQL: {e}")
            return False

    def update_ingestion_status(
        self, ingestion_id: str, status: str, additional_data: dict[str, Any] | None = None
    ) -> bool:
        """
        Update ingestion status in Redis cache

        Args:
            ingestion_id: Unique ingestion identifier
            status: New status (PENDING, PROCESSING, COMPLETED, FAILED)
            additional_data: Additional data to store

        Returns:
            Success status
        """
        try:
            redis_key = f"ingestion:{ingestion_id}"

            # Get existing metadata
            metadata = self.redis.get(redis_key)
            if not metadata:
                metadata = {"ingestion_id": ingestion_id}

            # Update status and timestamp
            metadata["status"] = status
            metadata["updated_at"] = datetime.utcnow().isoformat()

            if additional_data:
                metadata.update(additional_data)

            # Save back to Redis
            self.redis.set(redis_key, metadata, ttl=86400)
            logger.info(f"Updated ingestion status: {ingestion_id} -> {status}")

            return True

        except Exception as e:
            logger.error(f"Failed to update ingestion status: {e}")
            return False

    def get_ingestion_status(self, ingestion_id: str) -> dict[str, Any] | None:
        """Get ingestion status from cache"""
        try:
            redis_key = f"ingestion:{ingestion_id}"
            return self.redis.get(redis_key)
        except Exception as e:
            logger.error(f"Failed to get ingestion status: {e}")
            return None


def get_ingestion_orchestrator() -> IngestionOrchestrator:
    """Factory function to get ingestion orchestrator"""
    return IngestionOrchestrator()
