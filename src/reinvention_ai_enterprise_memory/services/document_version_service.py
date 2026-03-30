"""
Document Version Service - Handles document versioning logic for amendments
Manages version control for document updates and new document creation
"""

import logging
import uuid
from datetime import datetime

from ..repositories.ingestion_repository import IngestionRepository

logger = logging.getLogger(__name__)


class DocumentVersionService:
    """
    Service to handle document versioning logic for amendments
    
    Supports two scenarios:
    - Version Update: Both ingestion_id and document_id provided → Update existing document
    - New Document: Only ingestion_id provided (no document_id) → Create new document
    """

    def __init__(self, repository: IngestionRepository = None):
        self.repository = repository or IngestionRepository()

    async def prepare_batch_for_ingestion(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
    ) -> int:
        """
        Prepare a batch ingestion "version series" for an ingestion_id.

        Semantics:
        - If ingestion_id already exists in DB, increment latest version by +1
          and mark all previous rows for that ingestion_id as non-latest.
        - If it's the first time we see this ingestion_id, start at version=0.
        """
        try:
            exists = self.repository.ingestion_series_exists(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
            )

            latest_version = self.repository.get_latest_version(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
            )

            if not exists:
                logger.info(
                    f"Starting new ingestion series: ingestion_id={ingestion_id} -> version=0"
                )
                return 0

            new_version = latest_version + 1
            marked_old = self.repository.mark_previous_versions_old(
                ingestion_id=ingestion_id,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
            )

            if not marked_old:
                logger.warning(
                    f"Failed to mark previous versions non-latest for ingestion_id={ingestion_id}"
                )

            logger.info(
                f"Prepared ingestion series: ingestion_id={ingestion_id}, latest={latest_version} -> new_version={new_version}"
            )
            return new_version
        except Exception as e:
            logger.error(
                f"Error preparing batch ingestion for ingestion_id={ingestion_id}: {e!s}",
                exc_info=True,
            )
            raise

    async def prepare_document_for_ingestion(
        self,
        ingestion_id: str,
        document_id: str | None,
        tenant_id: str,
        classification_context: str,
        language: str,
        filename: str,
        file_size: int,
        minio_path: str,
        source_id: str | None = None,
        batch_version: int | None = None,
    ) -> tuple[str, int, bool]:
        """
        Prepare a document record for ingestion.
        
        Args:
            ingestion_id: Batch-level upload identifier
            document_id: Individual document identifier (None for new documents)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            filename: Original filename
            file_size: File size in bytes
            minio_path: MinIO storage path
            source_id: Optional project/source identifier
            batch_version: When provided, all documents in the batch use the same
                ingestion_id version. This is required for ingestion_id-driven
                latest/version semantics.
            
        Returns:
            Tuple of (document_id, version)
            - document_id: Generated or provided document_id
            - version: Version number (0 for new, incremented for amendments)
            
        Raises:
            ValueError: If document_id provided but not found
        """
        try:
            if batch_version is not None:
                # ingestion_id-driven semantics: all docs in this ingestion share the same version.
                if document_id:
                    exists = self.repository.document_exists(
                        document_id=document_id,
                        tenant_id=tenant_id,
                        classification_context=classification_context,
                        language=language,
                    )
                    if not exists:
                        error_msg = (
                            f"Document {document_id} not found for tenant {tenant_id}. "
                            f"Cannot create amendment for non-existent document."
                        )
                        logger.error(error_msg)
                        raise ValueError(error_msg)

                    success = await self.repository.create_document_version_record(
                        ingestion_id=ingestion_id,
                        document_id=document_id,
                        tenant_id=tenant_id,
                        filename=filename,
                        file_size=file_size,
                        classification_context=classification_context,
                        language=language,
                        minio_path=minio_path,
                        version=batch_version,
                        is_latest=True,
                        source_id=source_id,
                        status="PENDING",
                    )
                    if not success:
                        raise Exception(
                            f"Failed to create version record for document_id={document_id}"
                        )
                    logger.info(
                        f"✅ Document prepared (ingestion-driven): document_id={document_id}, "
                        f"version={batch_version}, is_latest=True"
                    )
                    return document_id, batch_version

                # No document_id provided => create a new document_id, but still use batch_version.
                new_document_id = str(uuid.uuid4())
                logger.info(
                    f"Creating new document (ingestion-driven): document_id={new_document_id}, "
                    f"ingestion_id={ingestion_id}, version={batch_version}"
                )

                success = await self.repository.create_document_version_record(
                    ingestion_id=ingestion_id,
                    document_id=new_document_id,
                    tenant_id=tenant_id,
                    filename=filename,
                    file_size=file_size,
                    classification_context=classification_context,
                    language=language,
                    minio_path=minio_path,
                    version=batch_version,
                    is_latest=True,
                    source_id=source_id,
                    status="PENDING",
                )

                if not success:
                    raise Exception(
                        f"Failed to create record for new document {new_document_id}"
                    )

                logger.info(
                    f"✅ New document prepared (ingestion-driven): document_id={new_document_id}, "
                    f"version={batch_version}, is_latest=True"
                )
                return new_document_id, batch_version

            # Backward-compatible behavior (document-driven amendments).
            if document_id:
                logger.info(
                    f"Processing amendment for document_id={document_id}, ingestion_id={ingestion_id}"
                )

                existing_doc = await self.repository.get_document_by_id(
                    document_id=document_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                )

                if not existing_doc:
                    error_msg = (
                        f"Document {document_id} not found for tenant {tenant_id}. "
                        f"Cannot create amendment for non-existent document."
                    )
                    logger.error(error_msg)
                    raise ValueError(error_msg)

                latest_version = existing_doc.get("version", 0)
                new_version = latest_version + 1

                marked_old = await self.repository.mark_document_versions_non_latest(
                    document_id=document_id,
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                )

                if not marked_old:
                    logger.warning(
                        f"Failed to mark previous versions as non-latest for {document_id}"
                    )

                success = await self.repository.create_document_version_record(
                    ingestion_id=ingestion_id,
                    document_id=document_id,
                    tenant_id=tenant_id,
                    filename=filename,
                    file_size=file_size,
                    classification_context=classification_context,
                    language=language,
                    minio_path=minio_path,
                    version=new_version,
                    is_latest=True,
                    source_id=source_id,
                    status="PENDING",
                )

                if not success:
                    raise Exception(f"Failed to create version record for {document_id}")

                logger.info(
                    f"✅ Amendment prepared: document_id={document_id}, "
                    f"version={new_version}, is_latest=True"
                )

                return document_id, new_version

            new_document_id = str(uuid.uuid4())
            logger.info(
                f"Creating new document: document_id={new_document_id}, ingestion_id={ingestion_id}"
            )

            success = await self.repository.create_document_version_record(
                ingestion_id=ingestion_id,
                document_id=new_document_id,
                tenant_id=tenant_id,
                filename=filename,
                file_size=file_size,
                classification_context=classification_context,
                language=language,
                minio_path=minio_path,
                version=0,
                is_latest=True,
                source_id=source_id,
                status="PENDING",
            )

            if not success:
                raise Exception(
                    f"Failed to create record for new document {new_document_id}"
                )

            logger.info(
                f"✅ New document prepared: document_id={new_document_id}, version=0, is_latest=True"
            )

            return new_document_id, 0
                
        except ValueError:
            # Re-raise validation errors
            raise
        except Exception as e:
            logger.error(
                f"Error preparing document for ingestion: {e}",
                exc_info=True
            )
            raise

    async def finalize_document_version(
        self,
        document_id: str,
        version: int,
        tenant_id: str,
        classification_context: str,
        language: str,
        status: str,
        total_chunks: int | None = None,
        error_message: str | None = None,
    ) -> bool:
        """
        Update document version record after processing completes
        
        Args:
            document_id: Document identifier
            version: Version number
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            status: Final status (COMPLETED or FAILED)
            total_chunks: Number of chunks created
            error_message: Error message if failed
            
        Returns:
            True if successful
        """
        try:
            return await self.repository.update_document_version_status(
                document_id=document_id,
                version=version,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                status=status,
                total_chunks=total_chunks,
                error_message=error_message,
                completed_timestamp=datetime.utcnow(),
            )
        except Exception as e:
            logger.error(f"Error finalizing document version: {e}", exc_info=True)
            return False
