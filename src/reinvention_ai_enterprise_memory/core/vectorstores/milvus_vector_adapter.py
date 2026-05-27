"""
Milvus Vector Store Adapter
Implements vector storage using Milvus for high-performance similarity search
"""

import logging
import os
from typing import Any

import psycopg2
from psycopg2 import sql
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.core.vectorstores.base_vector_store import (
    VectorStoreAdapter,
)

logger = logging.getLogger(__name__)


class MilvusVectorAdapter(VectorStoreAdapter):
    """Milvus vector store adapter for storing and searching embeddings"""

    def __init__(self):
        logger.info("Initializing Milvus Vector Adapter")
        self.milvus = get_milvus_adapter()

        # Initialize PostgreSQL connection for querying ingestions table
        # This is needed to determine which version is marked as is_latest
        try:
            self.pg_connection = psycopg2.connect(
                host=os.getenv("POSTGRES_HOST"),
                port=int(os.getenv("POSTGRES_PORT")),
                database=os.getenv("POSTGRES_DB"),
                user=os.getenv("POSTGRES_USER"),
                password=os.getenv("POSTGRES_PASSWORD"),
            )
            self.pg_cursor = self.pg_connection.cursor()
            logger.info("PostgreSQL connection initialized for ingestions table queries")
        except Exception as e:
            logger.error(f"Failed to initialize PostgreSQL connection: {e}")
            self.pg_connection = None
            self.pg_cursor = None

    def _extract_base_ingestion_id(self, full_ingestion_id: str) -> str:
        """
        Extract base ingestion_id from versioned ID.

        Format: "uuid_v0_hash" or "uuid_v1_hash" -> "uuid"

        Args:
            full_ingestion_id: Full ingestion ID with version suffix

        Returns:
            Base ingestion ID (UUID without version)
        """
        if not full_ingestion_id:
            return full_ingestion_id

        # Format: "8ff197a5-f6c3-47f2-8c97-6f99d53cb2b8_v0_36e10319"
        # Extract: "8ff197a5-f6c3-47f2-8c97-6f99d53cb2b8"
        parts = full_ingestion_id.split("_v")
        if len(parts) > 1:
            # Found version suffix, return everything before _v
            return parts[0]

        # No version suffix, return as-is
        return full_ingestion_id

    def _get_latest_versions_from_db(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        base_ingestion_ids: list[str],
    ) -> dict[str, int]:
        """
        Query PostgreSQL ingestions table to get which version is marked as is_latest for each ingestion_id.

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            base_ingestion_ids: List of base ingestion IDs (UUIDs without version suffix)

        Returns:
            Dict mapping base_ingestion_id -> latest version number
        """
        if not self.pg_cursor or not base_ingestion_ids:
            return {}

        try:
            # Build table name
            table_name = f"{tenant_id}_{classification_context}_{language}_ingestions".lower()

            # Query for is_latest=TRUE records
            query = sql.SQL(
                "SELECT ingestion_id, version FROM {} WHERE ingestion_id = ANY(%s) AND is_latest = TRUE"
            ).format(sql.Identifier(table_name))

            self.pg_cursor.execute(query, (base_ingestion_ids,))
            results = self.pg_cursor.fetchall()

            # Build mapping
            # There can be multiple rows per ingestion_id (e.g., multiple documents in one batch).
            # Take the max version to avoid overwriting with an arbitrary row.
            latest_versions: dict[str, int] = {}
            for ingestion_id, version in results:
                if ingestion_id not in latest_versions or version > latest_versions[ingestion_id]:
                    latest_versions[ingestion_id] = version

            logger.info(
                f"Queried ingestions table {table_name}: found latest versions for "
                f"{len(latest_versions)} out of {len(base_ingestion_ids)} ingestions"
            )

            return latest_versions

        except Exception as e:
            logger.error(f"Error querying ingestions table: {e}", exc_info=True)
            return {}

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

    def _resolve_collection_dimension(
        self,
        *,
        tenant_id: str,
        classification_context: str,
        language: str,
        source_id: str | None,
    ) -> int:
        # Use project-table dimension only for SOP context; all other contexts use env.
        if source_id and (classification_context or "").lower() == "sop":
            from src.reinvention_ai_enterprise_memory.repositories.project_repository import (
                ProjectRepository,
            )

            project_repo = ProjectRepository()
            try:
                project_dimension = project_repo.get_embedding_dimension_by_project_id(
                    project_id=source_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                )
            finally:
                project_repo.close()

            if project_dimension is None:
                raise ValueError(
                    f"Project embedding dimension not found for source_id={source_id}, "
                    f"tenant_id={tenant_id}, context={classification_context}, language={language}"
                )

            return int(project_dimension)

        return self._resolve_non_project_embedding_dimension()

    def store_embeddings(
        self,
        ingested_chunks_id: str = None,
        chunks: list[dict[str, Any]] = None,
        tenant_id: str = None,
        classification_context: str = None,
        language: str = None,
        file_name: str = None,
        version: int = 1,
        document_id: str = None,
        ingestion_id: str = None,
        source_id: str = None,
        **kwargs,
    ) -> bool:
        """
        Store embeddings in Milvus collection

        Args:
            ingested_chunks_id: Unique chunks batch identifier
            chunks: List of chunk dictionaries with chunk_text and chunk_embedding
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            file_name: Original file name
            version: Document version
            document_id: Document identifier (fallback to ingested_chunks_id if provided)
            ingestion_id: Batch/upload level ingestion ID for filtering
            source_id: Optional project_id — when provided, embeddings are stored in the
                       project-specific Milvus collection instead of the default tenant collection

        Returns:
            True if successful, False otherwise
        """
        try:
            if not chunks or not tenant_id:
                logger.warning("Missing required parameters for storing embeddings")
                return False

            # Use document_id or ingested_chunks_id as the document identifier
            doc_id = document_id or ingested_chunks_id
            # Use ingestion_id for batch-level tracking (defaults to doc_id if not provided)
            batch_ingestion_id = ingestion_id or doc_id

            logger.info(
                f"🔍 [DEBUG] Milvus store - Received document_id={document_id}, ingestion_id={ingestion_id}"
            )
            logger.info(
                f"🔍 [DEBUG] Milvus store - Calculated doc_id={doc_id}, batch_ingestion_id={batch_ingestion_id}"
            )

            # Resolve collection name using unified routing logic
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
                logger.error(f"Failed to resolve collection name: {e}")
                return False

            # Resolve collection dimension using the same routing rules as embedding generation:
            # project flow uses em_projects.embedding_dimension; non-project flow uses env.
            embedding_dimension = self._resolve_collection_dimension(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=source_id,
            )

            # Validate embeddings match the resolved target dimension before create/insert.
            first_embedding = next(
                (chunk["chunk_embedding"] for chunk in chunks if "chunk_embedding" in chunk),
                None,
            )
            if first_embedding is None:
                logger.error("No chunks contain embeddings — cannot determine collection dimension")
                return False
            actual_dimension = len(first_embedding)
            if actual_dimension != embedding_dimension:
                logger.error(
                    "Embedding dimension mismatch for collection %s: expected=%d, actual=%d",
                    collection_name,
                    embedding_dimension,
                    actual_dimension,
                )
                return False

            # Create collection if it doesn't exist (idempotent operation)
            description = (
                f"Project collection for project_id {source_id}"
                if source_id
                else f"Embeddings for {tenant_id} {classification_context} {language}"
            )
            collection_ok = self.milvus.create_collection(
                collection_name=collection_name,
                dimension=embedding_dimension,
                description=description,
            )
            if not collection_ok:
                logger.error(
                    "Collection creation/validation failed for %s (dim=%d) — aborting ingestion",
                    collection_name,
                    embedding_dimension,
                )
                return False

            logger.info(f"Storing {len(chunks)} embeddings in collection: {collection_name}")

            # Prepare embeddings data
            embeddings_data = []
            for idx, chunk in enumerate(chunks):
                if "chunk_embedding" not in chunk:
                    logger.warning(f"Chunk {chunk.get('chunk_id')} missing embedding, skipping")
                    continue

                # Convert chunk_id to numeric if possible, otherwise use index
                chunk_id = chunk.get("chunk_id")
                if isinstance(chunk_id, str):
                    try:
                        chunk_id = int(chunk_id.split("_")[-1]) if "_" in chunk_id else idx
                    except (ValueError, IndexError):
                        chunk_id = idx
                else:
                    chunk_id = int(chunk_id) if chunk_id else idx

                record = {
                    "ingestion_id": batch_ingestion_id,
                    "document_id": doc_id,
                    "version": version,
                    "chunk_id": chunk_id,
                    "text": chunk.get("chunk_text", ""),
                    "embedding": chunk["chunk_embedding"],
                    "metadata": {
                        "file_name": file_name,
                        "source_id": source_id,
                        "content_source": chunk.get("content_source", "text"),
                        "page_number": chunk.get("page_number"),
                        "topic_id": chunk.get("topic_id"),
                    },
                    "tenant_id": tenant_id,
                    "created_at": chunk.get("created_timestamp", None),
                }

                # Log first chunk to verify ingestion_id value
                if idx == 0:
                    logger.info(
                        f"🔍 [DEBUG] First chunk record - ingestion_id={record['ingestion_id']}, "
                        f"document_id={record['document_id']}, version={record['version']}"
                    )
                # project_id field only exists on project-scoped collections(_PR_XXXXXX_XX suffix)
                if source_id:
                    record["project_id"] = source_id
                embeddings_data.append(record)

            if not embeddings_data:
                logger.warning("No valid embeddings to store")
                return False

            logger.info(
                f"Storing {len(embeddings_data)} embeddings with version {version} in {collection_name}"
            )

            # Insert into Milvus
            success = self.milvus.insert_embeddings(
                collection_name=collection_name, embeddings_data=embeddings_data
            )

            if success:
                logger.info(
                    f"Successfully stored {len(embeddings_data)} embeddings in {collection_name}"
                )
            else:
                logger.error(f"Failed to insert embeddings into {collection_name}")

            return success

        except Exception as e:
            logger.error(f"Error storing embeddings in Milvus: {e!s}", exc_info=True)
            return False

    def search_similar(
        self,
        query_embedding: list[float],
        tenant_id: str,
        top_k: int = 10,
        classification_context: str = None,
        language: str = None,
        threshold: float = 0.0,
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Search for similar embeddings in Milvus

        Args:
            query_embedding: Query embedding vector
            tenant_id: Tenant identifier
            top_k: Number of results to return
            classification_context: Classification context for collection name
            language: Language code for collection name
            threshold: Similarity threshold (0.0 to 1.0)

        Returns:
            List of similar chunks
        """
        try:
            if not query_embedding or not tenant_id:
                logger.warning("Missing required parameters for searching")
                return []

            # Resolve collection name using unified routing logic.
            # This keeps behavior consistent with retrieval/ingestion services,
            # including dedicated context flows (e.g., mmd).
            from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import (
                resolve_collection_name,
            )

            source_id = kwargs.get("source_id")
            collection_name = resolve_collection_name(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=source_id,
            )

            logger.info(
                f"Searching in collection: {collection_name}, top_k: {top_k}, threshold: {threshold}"
            )

            # Search in Milvus
            results = self.milvus.search_similar(
                collection_name=collection_name,
                query_embedding=query_embedding,
                tenant_id=tenant_id,
                top_k=top_k,
            )

            # Filter by threshold if provided
            if threshold > 0.0:
                results = [r for r in results if r.get("score", 0) >= threshold]

            logger.info(f"Found {len(results)} similar embeddings")
            return results

        except Exception as e:
            logger.error(f"Error searching embeddings in Milvus: {e!s}", exc_info=True)
            return []

    def search_similar_chunks(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        query_embedding: list[float],
        limit: int = 10,
        threshold: float = 0.0,
        source_id: str = None,
        version: int = -1,
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Search for similar chunks using hybrid search with version support

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            query_embedding: Query vector embedding
            limit: Maximum number of results to return
            threshold: Minimum similarity threshold (0.0 to 1.0)
            source_id: Optional source_id filter
            version: Document version to search (-1 for latest ONLY, or specific version number)

        Returns:
            List of chunk records with cosine_similarity field (latest version only if version=-1)
        """
        try:
            if not query_embedding or not tenant_id:
                logger.warning("Missing required parameters for searching")
                return []

            # Resolve collection name using unified routing logic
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
                logger.error(f"Failed to resolve collection name: {e}")
                return []

            # Determine which version to search
            specified_version = None if version == -1 else version
            is_latest_search = version == -1

            logger.info(
                f"Searching collection: {collection_name}, "
                f"limit: {limit}, threshold: {threshold}, "
                f"version: {'LATEST_ONLY' if version == -1 else f'v{version}'}, "
                f"source_id: {source_id}"
            )

            # Use hybrid search with version filtering
            # When version=-1, fetch 3x results to ensure we have enough after dedup
            # When version=N, fetch 1.5x results since we're filtering server-side
            fetch_limit = limit * 3 if is_latest_search else int(limit * 1.5)

            results = self.milvus.search_similar_semantic(
                collection_name=collection_name,
                query_embedding=query_embedding,
                tenant_id=tenant_id,
                top_k=fetch_limit,
                specified_version=specified_version,
            )

            # Filter by threshold and apply source_id filter
            filtered_results = []
            for result in results:
                score = result.get("score", 0)

                # Check if score meets threshold
                if score >= threshold:
                    # Extract metadata
                    metadata_raw = result.get("metadata", {})
                    if isinstance(metadata_raw, str):
                        try:
                            import json

                            metadata = json.loads(metadata_raw)
                        except (json.JSONDecodeError, TypeError, ValueError):
                            metadata = {}
                    else:
                        metadata = metadata_raw or {}

                    # Transform result to match expected format
                    # project_id is a top-level Milvus field (not inside metadata)
                    result_project_id = result.get("project_id") or None

                    chunk_data = {
                        "ingested_chunks_id": result.get("ingestion_id"),
                        "chunk_id": result.get("chunk_id"),
                        "chunk_text": result.get("text", ""),
                        "file_name": metadata.get("file_name"),
                        "page_number": metadata.get("page_number"),
                        "topic_id": metadata.get("topic_id"),
                        "version": (
                            int(result.get("version"))
                            if result.get("version") is not None
                            else int(metadata.get("version", 1))
                        ),
                        "source_id": result_project_id,
                        "cosine_similarity": score,
                    }

                    # Apply source_id filter if provided
                    if source_id is None or chunk_data.get("source_id") == source_id:
                        filtered_results.append(chunk_data)

            # Sort by score (descending) and limit
            # Deduplication removed - return all matching chunks regardless of version
            filtered_results.sort(key=lambda x: x["cosine_similarity"], reverse=True)
            filtered_results = filtered_results[:limit]

            logger.info(f"Returning {len(filtered_results)} chunks (latest-only enforced in Milvus)")

            logger.info(
                f"Found {len(filtered_results)} chunks with similarity >= {threshold} "
                f"in {collection_name}"
            )

            return filtered_results

        except Exception as e:
            logger.error(
                "[MILVUS_ERROR] Error in search_similar_chunks — returning empty result set. "
                "Check Milvus connectivity. Error: %s",
                e,
                exc_info=True,
            )
            return []

    def mark_previous_chunks_old(
        self, ingestion_id: str, tenant_id: str, classification_context: str, language: str
    ) -> bool:
        """
        No-op for Milvus - version filtering handled at query time

        Args:
            ingestion_id: Ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            True (no-op)
        """
        logger.info(
            "mark_previous_chunks_old called for Milvus (no-op - version filtering at query time)"
        )
        return True

    def update_latest_version(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        target_version: int,
    ) -> bool:
        """
        No-op for Milvus - version filtering handled at query time

        Args:
            ingestion_id: Ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            target_version: Version to mark as latest

        Returns:
            True (no-op)
        """
        logger.info(
            "update_latest_version called for Milvus (no-op - version filtering at query time)"
        )
        return True

    def close(self):
        """Close Milvus and PostgreSQL connections"""
        try:
            self.milvus.close()
            logger.info("Milvus connection closed")
        except Exception as e:
            logger.error(f"Error closing Milvus connection: {e!s}")

        try:
            if hasattr(self, "pg_cursor") and self.pg_cursor:
                self.pg_cursor.close()
            if hasattr(self, "pg_connection") and self.pg_connection:
                self.pg_connection.close()
                logger.info("PostgreSQL connection closed")
        except Exception as e:
            logger.error(f"Error closing PostgreSQL connection: {e!s}")
