"""
Repository for ingestion tracking database operations with version control
Dynamic table support - queries tables based on tenant/classification/language
Tables are manually created in RDS (POC mode)
"""

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session
from src.reinvention_ai_enterprise_memory.config.database import SessionLocal, get_table_name
from src.reinvention_ai_enterprise_memory.models.ingestion import IngestionStatus

logger = logging.getLogger(__name__)


class IngestionRepository:
    """Repository for ingestion tracking operations with dynamic tables"""

    def __init__(self):
        self.db: Session = SessionLocal()

    def create_table_if_not_exists(self, table_name: str) -> bool:
        """
        Create ingestion tracking table if it doesn't exist

        Args:
            table_name: Name of the table to create

        Returns:
            True if successful or table already exists
        """
        try:
            # Sanitize table name for use in index names (replace hyphens and special chars)
            safe_table_name = (
                table_name.replace("-", "_").replace(".", "_").replace('"', "").lower()
            )

            create_table_query = text(f"""
                CREATE TABLE IF NOT EXISTS "{table_name}" (
                    id SERIAL PRIMARY KEY,
                    ingestion_id VARCHAR(255) NOT NULL,
                    document_id VARCHAR(255),
                    trace_id VARCHAR(255),
                    source_id VARCHAR(255),
                    file_name VARCHAR(500) NOT NULL,
                    version INTEGER NOT NULL DEFAULT 0,
                    is_latest BOOLEAN NOT NULL DEFAULT TRUE,
                    ingested_chunks_id VARCHAR(500),
                    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
                    error_message TEXT,
                    total_chunks INTEGER,
                    total_topics INTEGER,
                    file_size INTEGER,
                    minio_path VARCHAR(1000),
                    kafka_published BOOLEAN DEFAULT FALSE,
                    upload_batch_id VARCHAR(255),
                    last_accessed_at TIMESTAMP,
                    is_purged BOOLEAN NOT NULL DEFAULT FALSE,
                    purged_at TIMESTAMP,
                    created_timestamp TIMESTAMP NOT NULL,
                    updated_timestamp TIMESTAMP NOT NULL,
                    completed_timestamp TIMESTAMP,
                    UNIQUE(document_id, version)
                );
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_ingestion_id" 
                ON "{table_name}" (ingestion_id);
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_document_id" 
                ON "{table_name}" (document_id);
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_source_id" 
                ON "{table_name}" (source_id);
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_is_latest" 
                ON "{table_name}" (is_latest);
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_version" 
                ON "{table_name}" (version);
                
                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_status" 
                ON "{table_name}" (status);

                CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_purge_eligibility"
                ON "{table_name}" (is_latest, is_purged, last_accessed_at);
            """)

            self.db.execute(create_table_query)
            self.db.commit()
            logger.info(f"Table {table_name} created or already exists")

            # Migration: Add completed_timestamp column to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}" 
                    ADD COLUMN IF NOT EXISTS completed_timestamp TIMESTAMP;
                """)
                self.db.execute(alter_query)
                self.db.commit()
                logger.info(
                    f"Migration: completed_timestamp column added to {table_name} if not exists"
                )
            except Exception as migration_error:
                logger.warning(f"Migration warning for {table_name}: {migration_error!s}")
                # Continue even if migration fails (column might already exist)

            # Migration: Add minio_path column to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}" 
                    ADD COLUMN IF NOT EXISTS minio_path VARCHAR(1000);
                """)
                self.db.execute(alter_query)
                self.db.commit()
                logger.info(f"Migration: minio_path column added to {table_name} if not exists")
            except Exception as migration_error:
                logger.warning(f"Migration warning for minio_path: {migration_error!s}")
                # Continue even if migration fails (column might already exist)

            # Migration: Add kafka_published column to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}" 
                    ADD COLUMN IF NOT EXISTS kafka_published BOOLEAN DEFAULT FALSE;
                """)
                self.db.execute(alter_query)
                self.db.commit()
                logger.info(
                    f"Migration: kafka_published column added to {table_name} if not exists"
                )
            except Exception as migration_error:
                logger.warning(f"Migration warning for kafka_published: {migration_error!s}")
                # Continue even if migration fails (column might already exist)

            # Migration: Add upload_batch_id column to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}" 
                    ADD COLUMN IF NOT EXISTS upload_batch_id VARCHAR(255);
                """)
                self.db.execute(alter_query)
                self.db.commit()
                logger.info(
                    f"Migration: upload_batch_id column added to {table_name} if not exists"
                )
            except Exception as migration_error:
                logger.warning(f"Migration warning for upload_batch_id: {migration_error!s}")
                # Continue even if migration fails (column might already exist)

            # Migration: Add purge lifecycle columns to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}"
                    ADD COLUMN IF NOT EXISTS last_accessed_at TIMESTAMP,
                    ADD COLUMN IF NOT EXISTS is_purged BOOLEAN NOT NULL DEFAULT FALSE,
                    ADD COLUMN IF NOT EXISTS purged_at TIMESTAMP;
                """)
                self.db.execute(alter_query)
                self.db.commit()

                index_query = text(f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_purge_eligibility"
                    ON "{table_name}" (is_latest, is_purged, last_accessed_at);
                """)
                self.db.execute(index_query)
                self.db.commit()
                logger.info(
                    f"Migration: purge lifecycle columns/index added to {table_name} if not exists"
                )
            except Exception as migration_error:
                logger.warning(f"Migration warning for purge lifecycle columns: {migration_error!s}")

            # Migration: Create index on upload_batch_id for batch queries
            try:
                safe_table_name = (
                    table_name.replace("-", "_").replace(".", "_").replace('"', "").lower()
                )
                index_query = text(f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_upload_batch_id" 
                    ON "{table_name}" (upload_batch_id);
                """)
                self.db.execute(index_query)
                self.db.commit()
                logger.info(
                    f"Migration: Index on upload_batch_id created for {table_name} if not exists"
                )
            except Exception as migration_error:
                logger.warning(f"Migration warning for upload_batch_id index: {migration_error!s}")

            # Migration: Add document_id column to existing tables if missing
            try:
                alter_query = text(f"""
                    ALTER TABLE "{table_name}" 
                    ADD COLUMN IF NOT EXISTS document_id VARCHAR(255);
                """)
                self.db.execute(alter_query)
                self.db.commit()
                logger.info(f"Migration: document_id column added to {table_name} if not exists")

                # Create index for document_id if it doesn't exist
                index_query = text(f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_document_id" 
                    ON "{table_name}" (document_id);
                """)
                self.db.execute(index_query)
                self.db.commit()
                logger.info(f"Migration: document_id index added to {table_name} if not exists")

                # Create index for source_id if it doesn't exist
                source_index_query = text(f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_source_id" 
                    ON "{table_name}" (source_id);
                """)
                self.db.execute(source_index_query)
                self.db.commit()
                logger.info(f"Migration: source_id index added to {table_name} if not exists")
            except Exception as migration_error:
                logger.warning(f"Migration warning for {table_name}: {migration_error!s}")
                # Continue even if migration fails (column might already exist)

            return True

        except Exception as e:
            logger.error(f"Error creating table {table_name}: {e!s}", exc_info=True)
            try:
                self.db.rollback()
            except Exception as rollback_error:
                logger.error(f"Failed to rollback transaction: {rollback_error!s}", exc_info=True)
            return False

    def get_latest_version(
        self, ingestion_id: str, tenant_id: str, classification_context: str, language: str
    ) -> int:
        """
        Get the latest version number for an ingestion_id

        Args:
            ingestion_id: Ingestion identifier (can be versioned like uuid_v3_hash)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            Latest version number, or 0 if not found
        """
        try:
            # Extract base ingestion_id (remove version suffix if present)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before querying
            if not self.create_table_if_not_exists(table_name):
                logger.warning(f"Failed to create or verify table {table_name}")
                return 0

            query = text(f"""
                SELECT version FROM "{table_name}"
                WHERE ingestion_id = :ingestion_id
                ORDER BY version DESC
                LIMIT 1
            """)

            result = self.db.execute(query, {"ingestion_id": base_ingestion_id}).fetchone()
            return result[0] if result else 0

        except Exception as e:
            logger.error(f"Error getting latest version: {e!s}", exc_info=True)
            return 0

    def ingestion_series_exists(
        self, ingestion_id: str, tenant_id: str, classification_context: str, language: str
    ) -> bool:
        """
        Return True if any record exists for the base ingestion_id.

        This is used to decide whether a new ingestion_id series starts at version 0
        or should increment the latest version by +1.
        """
        try:
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)
            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before querying
            if not self.create_table_if_not_exists(table_name):
                logger.warning(f"Failed to create or verify table {table_name}")
                return False

            query = text(f"""
                SELECT 1
                FROM "{table_name}"
                WHERE ingestion_id = :ingestion_id
                LIMIT 1
            """)
            result = self.db.execute(
                query, {"ingestion_id": base_ingestion_id}
            ).fetchone()
            return result is not None
        except Exception as e:
            logger.error(
                f"Error checking ingestion series existence: {e!s}",
                exc_info=True,
            )
            return False

    def document_exists(
        self, document_id: str, tenant_id: str, classification_context: str, language: str
    ) -> bool:
        """
        Return True if a document_id exists in the ingestions table (any version).
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Ensure table exists before querying
            if not self.create_table_if_not_exists(table_name):
                logger.warning(f"Failed to create or verify table {table_name}")
                return False

            query = text(f"""
                SELECT 1
                FROM "{table_name}"
                WHERE document_id = :document_id
                LIMIT 1
            """)
            result = self.db.execute(
                query, {"document_id": document_id}
            ).fetchone()
            return result is not None
        except Exception as e:
            logger.error(
                f"Error checking document existence: {e!s}",
                exc_info=True,
            )
            return False

    def mark_previous_versions_old(
        self, ingestion_id: str, tenant_id: str, classification_context: str, language: str
    ) -> bool:
        """
        Mark all previous versions as not latest (for amendments)

        Args:
            ingestion_id: Ingestion identifier (can be versioned like uuid_v3_hash)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            True if successful
        """
        try:
            # Extract base ingestion_id (remove version suffix if present)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before updating
            if not self.create_table_if_not_exists(table_name):
                logger.error(f"Failed to create or verify table {table_name}")
                return False

            query = text(f"""
                UPDATE "{table_name}"
                SET is_latest = FALSE
                WHERE ingestion_id = :ingestion_id
            """)

            self.db.execute(query, {"ingestion_id": base_ingestion_id})
            self.db.commit()
            return True

        except Exception as e:
            logger.error(f"Error marking previous versions as old: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    def create_ingestion(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        trace_id: str,
        source_id: str | None,
        file_name: str,
        file_size: int | None = None,
        is_amendment: bool = False,
    ) -> tuple[bool, int, str]:
        """
        Create a new ingestion record with version control in dynamic table

        Args:
            ingestion_id: Ingestion identifier (same for all versions of same file)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            trace_id: Trace ID
            source_id: Optional source/use case identifier
            file_name: File name
            file_size: File size in bytes (optional)
            is_amendment: True if this is an amendment to existing document

        Returns:
            Tuple of (success, version, ingested_chunks_id)
        """
        try:
            # Get dynamic table name
            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before inserting
            if not self.create_table_if_not_exists(table_name):
                logger.error(f"Failed to create table {table_name}")
                return False, 0, ""

            # Extract base ingestion_id (user might provide versioned ID)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            # Determine version
            if is_amendment:
                latest_version = self.get_latest_version(
                    base_ingestion_id, tenant_id, classification_context, language
                )
                version = latest_version + 1
                # Mark previous versions as not latest (new version becomes latest)
                self.mark_previous_versions_old(
                    base_ingestion_id, tenant_id, classification_context, language
                )
            else:
                # New document (no ingestion_id provided) starts at version 0
                version = 0

            # Generate unique ingested_chunks_id
            ingested_chunks_id = f"{base_ingestion_id}_v{version}_{uuid.uuid4().hex[:8]}"

            # Insert into dynamic table (new version is latest)
            query = text(f"""
                INSERT INTO "{table_name}" (
                    ingestion_id, trace_id, source_id, file_name, file_size, version, is_latest,
                    ingested_chunks_id, status, last_accessed_at, is_purged,
                    created_timestamp, updated_timestamp
                ) VALUES (
                    :ingestion_id, :trace_id, :source_id, :file_name, :file_size, :version, :is_latest,
                    :ingested_chunks_id, :status, :last_accessed_at, :is_purged,
                    :created_timestamp, :updated_timestamp
                )
            """)

            self.db.execute(
                query,
                {
                    "ingestion_id": base_ingestion_id,
                    "trace_id": trace_id,
                    "source_id": source_id,
                    "file_name": file_name,
                    "file_size": file_size,
                    "version": version,
                    "is_latest": True,
                    "ingested_chunks_id": ingested_chunks_id,
                    "status": IngestionStatus.PENDING.value,
                    "last_accessed_at": datetime.utcnow(),
                    "is_purged": False,
                    "created_timestamp": datetime.utcnow(),
                    "updated_timestamp": datetime.utcnow(),
                },
            )

            self.db.commit()
            logger.info(
                f"Created ingestion record: {base_ingestion_id} v{version} in table {table_name}"
            )

            return True, version, ingested_chunks_id

        except Exception as e:
            logger.error(f"Error creating ingestion: {e!s}", exc_info=True)
            self.db.rollback()
            return False, 0, ""

    def get_ingestion(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        version: int | None = None,
    ) -> dict[str, Any] | None:
        """
        Get ingestion record by ID (optionally specific version)

        Args:
            ingestion_id: Ingestion identifier (can be versioned like uuid_v3_hash)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            version: Specific version to retrieve (None for latest)

        Returns:
            Ingestion record as dictionary or None
        """
        try:
            # Extract base ingestion_id (remove version suffix if present)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            if version is not None:
                # Get specific version
                query = text(f"""
                    SELECT * FROM "{table_name}"
                    WHERE ingestion_id = :ingestion_id AND version = :version
                """)
                result = self.db.execute(
                    query, {"ingestion_id": base_ingestion_id, "version": version}
                ).fetchone()
            else:
                # Get latest version (current active version)
                query = text(f"""
                    SELECT * FROM "{table_name}"
                    WHERE ingestion_id = :ingestion_id AND is_latest = TRUE
                """)
                result = self.db.execute(query, {"ingestion_id": base_ingestion_id}).fetchone()

            if result:
                return dict(result._mapping)
            return None

        except Exception as e:
            logger.error(f"Error getting ingestion: {e!s}", exc_info=True)
            return None

    def get_documents_by_ingestion_id(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
    ) -> list[dict[str, Any]]:
        """
        Get all documents for a given upload batch ingestion_id

        Args:
            ingestion_id: Upload-level batch ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            List of document records
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            query = text(f"""
                SELECT ingestion_id, document_id, upload_batch_id, source_id, file_name, file_size, 
                       status, total_chunks, error_message, minio_path, kafka_published, 
                       version, is_latest,
                       created_timestamp, updated_timestamp, completed_timestamp
                FROM "{table_name}"
                WHERE ingestion_id = :ingestion_id AND is_latest = TRUE
                ORDER BY created_timestamp DESC
            """)
            result = self.db.execute(query, {"ingestion_id": ingestion_id}).fetchall()

            return [dict(row._mapping) for row in result]

        except Exception as e:
            logger.error(f"Error getting documents by ingestion_id: {e!s}", exc_info=True)
            return []

    def update_status(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        version: int,
        status: str,
        error_message: str | None = None,
        total_chunks: int | None = None,
        total_topics: int | None = None,
    ) -> bool:
        """
        Update ingestion status

        Args:
            ingestion_id: Ingestion identifier (can be versioned like uuid_v3_hash)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            version: Version number
            status: New status
            error_message: Error message if failed
            total_chunks: Total chunks processed
            total_topics: Total topics identified

        Returns:
            True if successful
        """
        try:
            # Extract base ingestion_id (remove version suffix if present)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before updating
            if not self.create_table_if_not_exists(table_name):
                logger.error(f"Failed to create or verify table {table_name}")
                return False

            # Set completed_timestamp if status is COMPLETED or FAILED
            completed_ts = (
                datetime.utcnow()
                if status in [IngestionStatus.COMPLETED.value, IngestionStatus.FAILED.value]
                else None
            )

            query = text(f"""
                UPDATE "{table_name}"
                SET status = :status,
                    error_message = :error_message,
                    total_chunks = :total_chunks,
                    total_topics = :total_topics,
                    updated_timestamp = :updated_timestamp,
                    completed_timestamp = :completed_timestamp
                WHERE ingestion_id = :ingestion_id AND version = :version
            """)

            self.db.execute(
                query,
                {
                    "status": status,
                    "error_message": error_message,
                    "total_chunks": total_chunks,
                    "total_topics": total_topics,
                    "updated_timestamp": datetime.utcnow(),
                    "completed_timestamp": completed_ts,
                    "ingestion_id": base_ingestion_id,
                    "version": version,
                },
            )

            self.db.commit()
            return True

        except Exception as e:
            logger.error(f"Error updating status: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    def rollback_to_version(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        target_version: int,
    ) -> bool:
        """
        Rollback to a specific version by making it active (is_latest unchanged)

        Args:
            ingestion_id: Ingestion identifier (can be versioned like uuid_v3_hash)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            target_version: Version to rollback to

        Returns:
            True if successful
        """
        try:
            # Extract base ingestion_id (remove version suffix if present)
            base_ingestion_id = self._extract_base_ingestion_id(ingestion_id)

            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")

            # Ensure table exists before querying
            if not self.create_table_if_not_exists(table_name):
                logger.error(f"Failed to create or verify table {table_name}")
                return False

            # Debug: List all versions for this ingestion_id
            debug_query = text(f"""
                SELECT version, status, is_latest, ingested_chunks_id FROM "{table_name}"
                WHERE ingestion_id = :ingestion_id
                ORDER BY version DESC
            """)

            all_versions = self.db.execute(
                debug_query, {"ingestion_id": base_ingestion_id}
            ).fetchall()
            if all_versions:
                logger.info(
                    f"Found {len(all_versions)} version(s) for ingestion {base_ingestion_id}:"
                )
                for v in all_versions:
                    logger.info(
                        f"  Version {v[0]}: status={v[1]}, is_latest={v[2]}, chunks_id={v[3]}"
                    )
            else:
                logger.error(
                    f"No versions found for ingestion_id {base_ingestion_id} in table {table_name}"
                )
                logger.info("Attempting to query all records in table to verify...")
                count_query = text(f'SELECT COUNT(*) FROM "{table_name}"')
                total_records = self.db.execute(count_query).fetchone()[0]
                logger.info(f"Total records in {table_name}: {total_records}")
                return False

            # First, verify that the target version exists and is completed
            check_query = text(f"""
                SELECT status, version FROM "{table_name}"
                WHERE ingestion_id = :ingestion_id AND version = :version
            """)

            result = self.db.execute(
                check_query, {"ingestion_id": base_ingestion_id, "version": target_version}
            ).fetchone()

            if not result:
                logger.error(
                    f"Version {target_version} not found for ingestion {base_ingestion_id}"
                )
                return False

            if result[0] != IngestionStatus.COMPLETED.value:
                logger.error(
                    f"Cannot rollback to version {target_version} - status is {result[0]}, must be COMPLETED"
                )
                return False

            # Mark all versions as not latest
            update_all_query = text(f"""
                UPDATE "{table_name}"
                SET is_latest = FALSE, updated_timestamp = :updated_timestamp
                WHERE ingestion_id = :ingestion_id
            """)

            self.db.execute(
                update_all_query,
                {"ingestion_id": base_ingestion_id, "updated_timestamp": datetime.utcnow()},
            )

            # Mark target version as latest
            update_target_query = text(f"""
                UPDATE "{table_name}"
                SET is_latest = TRUE, updated_timestamp = :updated_timestamp
                WHERE ingestion_id = :ingestion_id AND version = :version
            """)

            self.db.execute(
                update_target_query,
                {
                    "ingestion_id": base_ingestion_id,
                    "version": target_version,
                    "updated_timestamp": datetime.utcnow(),
                },
            )

            self.db.commit()
            logger.info(
                f"Successfully rolled back ingestion {base_ingestion_id} to version {target_version} (marked as latest)"
            )
            return True

        except Exception as e:
            logger.error(f"Error rolling back to version: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    @staticmethod
    def _extract_base_ingestion_id(full_ingestion_id: str) -> str:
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

    async def create_ingestion_record(
        self,
        ingestion_id: str,
        tenant_id: str,
        filename: str,
        file_size: int,
        classification_context: str,
        language: str,
        minio_path: str,
        document_id: str | None = None,
        batch_id: str | None = None,
        source_id: str | None = None,
        status: str = "PENDING",
        metadata: dict[str, Any] = None,
    ) -> bool:
        """
        Create ingestion record for batch processing

        Args:
            ingestion_id: Upload operation identifier (same for all files in a batch)
            tenant_id: Tenant identifier
            filename: File name
            file_size: File size in bytes
            classification_context: Classification context
            language: Language code
            minio_path: Path in MinIO storage
            document_id: Document identifier (unique per file, used as DB primary key)
            batch_id: Optional batch identifier (deprecated, use ingestion_id)
            source_id: Optional project_id for project-based routing (e.g., PR_141644_03)
            status: Initial status
            metadata: Additional metadata

        Returns:
            bool: Success status
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Create table if not exists
            self.create_table_if_not_exists(table_name)

            # Prepare metadata
            full_metadata = metadata or {}
            full_metadata["upload_ingestion_id"] = ingestion_id
            if batch_id:
                full_metadata["batch_id"] = batch_id

            # Insert record
            insert_query = text(f"""
                INSERT INTO "{table_name}" (
                    ingestion_id, document_id, file_name, version, is_latest, status, file_size,
                    minio_path, kafka_published, upload_batch_id, source_id,
                    last_accessed_at, is_purged,
                    created_timestamp, updated_timestamp, trace_id
                ) VALUES (
                    :ingestion_id, :document_id, :file_name, 0, TRUE, :status, :file_size,
                    :minio_path, :kafka_published, :upload_batch_id, :source_id,
                    :last_accessed_at, :is_purged,
                    :created_timestamp, :updated_timestamp, :trace_id
                )
            """)

            self.db.execute(
                insert_query,
                {
                    "ingestion_id": ingestion_id,  # Batch/upload level ID
                    "document_id": document_id
                    or ingestion_id,  # Individual file ID (fallback to ingestion_id for single uploads)
                    "file_name": filename,
                    "status": status,
                    "file_size": file_size,
                    "minio_path": minio_path,  # Store MinIO object path
                    "kafka_published": False,  # Will be updated after Kafka publish
                    "upload_batch_id": ingestion_id,  # Keep for backward compatibility
                    "source_id": source_id,  # Store project_id for project-based routing (NULL for normal flow)
                    "last_accessed_at": datetime.utcnow(),
                    "is_purged": False,
                    "created_timestamp": datetime.utcnow(),
                    "updated_timestamp": datetime.utcnow(),
                    "trace_id": full_metadata.get("trace_id"),
                },
            )

            self.db.commit()
            logger.info(
                f"✅ Created ingestion record: ingestion_id={ingestion_id}, document_id={document_id or ingestion_id} in {table_name}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Error creating ingestion record: {e}", exc_info=True)
            self.db.rollback()
            return False

    async def get_batch_status_from_db(self, batch_id: str) -> dict[str, Any] | None:
        """
        Get status of all documents in a batch from database

        Args:
            batch_id: Batch identifier

        Returns:
            dict: Batch status summary with all document details
        """
        try:
            logger.info(f"🔍 Querying batch status from database: {batch_id}")

            # Extract tenant info from batch_id metadata
            # We need to search across all ingestion tables to find the batch
            # Get list of all tables that match the pattern *_Ingestions

            tables_query = text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name LIKE '%_Ingestions'
            """)

            tables_result = self.db.execute(tables_query)
            tables = [row.table_name for row in tables_result.fetchall()]

            logger.info(f"Searching {len(tables)} tables for batch_id: {batch_id}")

            # Search each table for the batch_id
            all_documents = []
            tenant_id = None
            classification_context = None
            language = None

            for table_name in tables:
                try:
                    # Query using actual schema columns
                    query = text(f"""
                        SELECT 
                            ingestion_id,
                            document_id,
                            file_name,
                            file_size,
                            status,
                            total_chunks,
                            error_message,
                            minio_path,
                            kafka_published,
                            source_id,
                            created_timestamp,
                            completed_timestamp
                        FROM "{table_name}"
                        WHERE upload_batch_id = :batch_id
                        ORDER BY created_timestamp DESC
                    """)

                    result = self.db.execute(query, {"batch_id": batch_id})
                    rows = result.fetchall()

                    logger.info(f"Table {table_name}: found {len(rows)} rows")

                    if rows:
                        # Extract tenant info from table name: {tenant}_{context}_{lang}_Ingestions
                        if not tenant_id:
                            parts = table_name.rsplit("_Ingestions", 1)[0].split("_")
                            if len(parts) >= 3:
                                language = parts[-1]
                                classification_context = parts[-2]
                                tenant_id = "_".join(parts[:-2])
                                logger.info(
                                    f"Extracted from table name: tenant={tenant_id}, "
                                    f"context={classification_context}, lang={language}"
                                )

                        # Found the batch in this table
                        for row in rows:
                            all_documents.append(
                                {
                                    "ingestion_id": row.ingestion_id,
                                    "document_id": row.document_id,
                                    "filename": row.file_name,
                                    "file_size": row.file_size,
                                    "status": row.status,
                                    "chunks_count": row.total_chunks,
                                    "error_message": row.error_message,
                                    "minio_path": row.minio_path,
                                    "kafka_published": row.kafka_published,
                                    "source_id": row.source_id,
                                    "created_at": row.created_timestamp.isoformat()
                                    if row.created_timestamp
                                    else None,
                                    "completed_at": row.completed_timestamp.isoformat()
                                    if row.completed_timestamp
                                    else None,
                                }
                            )

                except Exception as table_error:
                    # Table might not have the expected schema, skip it
                    logger.debug(f"Skipping table {table_name}: {table_error}")
                    continue

            if not all_documents:
                logger.warning(f"⚠️ No documents found for batch_id: {batch_id}")
                return None

            # Calculate summary statistics
            total_documents = len(all_documents)
            completed_count = sum(1 for doc in all_documents if doc["status"] == "COMPLETED")
            failed_count = sum(1 for doc in all_documents if doc["status"] == "FAILED")
            pending_count = sum(1 for doc in all_documents if doc["status"] == "PENDING")
            # processing_count = sum(1 for doc in all_documents if doc["status"] == "PROCESSING")

            # Determine overall status
            if failed_count == total_documents:
                overall_status = "FAILED"
            elif completed_count == total_documents:
                overall_status = "COMPLETED"
            else:
                overall_status = "PENDING"

            return {
                "batch_id": batch_id,
                "tenant_id": tenant_id,
                "classification_context": classification_context,
                "language": language,
                "status": overall_status,
                "total_documents": total_documents,
                "completed_count": completed_count,
                # "processing_count": processing_count,
                "failed_count": failed_count,
                "pending_count": pending_count,
                "documents": all_documents,
                "created_at": all_documents[0]["created_at"] if all_documents else None,
            }

        except Exception as e:
            logger.error(f"❌ Error querying batch status: {e}", exc_info=True)
            return None

    async def update_ingestion_status_simple(
        self,
        ingestion_id: str,
        document_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        status: str,
        error_message: str | None = None,
        chunks_count: int | None = None,
        vectors_count: int | None = None,
    ) -> bool:
        """
        Update ingestion status (simplified for Kafka consumer)

        Args:
            ingestion_id: Batch/upload ingestion identifier (series id)
            document_id: Individual document identifier (the row-level key in this table)
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            status: New status
            error_message: Optional error message
            chunks_count: Number of chunks created
            vectors_count: Number of vectors stored

        Returns:
            bool: Success status
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            update_query = text(f"""
                UPDATE "{table_name}"
                SET status = :status,
                    error_message = :error_message,
                    total_chunks = :chunks_count,
                    updated_timestamp = :updated_timestamp,
                    completed_timestamp = CASE 
                        WHEN :status IN ('COMPLETED', 'FAILED') THEN :completed_timestamp
                        ELSE completed_timestamp
                    END
                WHERE ingestion_id = :ingestion_id
                  AND document_id = :document_id
                  AND is_latest = TRUE
            """)

            self.db.execute(
                update_query,
                {
                    "ingestion_id": ingestion_id,
                    "document_id": document_id,
                    "status": status,
                    "error_message": error_message,
                    "chunks_count": chunks_count,
                    "updated_timestamp": datetime.utcnow(),
                    "completed_timestamp": datetime.utcnow(),
                },
            )

            self.db.commit()
            logger.info(f"✅ Updated ingestion status: {ingestion_id} -> {status}")
            return True

        except Exception as e:
            logger.error(f"❌ Error updating ingestion status: {e}", exc_info=True)
            self.db.rollback()
            return False

    def touch_ingestion_versions(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_version_pairs: list[tuple[str, int | None]],
    ) -> bool:
        """Update last_accessed_at for retrieved ingestion/version pairs."""
        if not ingestion_version_pairs:
            return True

        try:
            table_name = get_table_name(tenant_id, classification_context, language, "ingestions")
            table_exists = self.db.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.tables
                        WHERE table_schema = 'public'
                          AND LOWER(table_name) = LOWER(:table_name)
                    )
                    """
                ),
                {"table_name": table_name},
            ).scalar()
            if not table_exists:
                logger.warning(
                    "Skipping touch_ingestion_versions because table does not exist: %s",
                    table_name,
                )
                return True

            now = datetime.utcnow()
            updated_any = False
            query_with_version = text(f"""
                UPDATE "{table_name}"
                SET last_accessed_at = :last_accessed_at
                WHERE ingestion_id = :ingestion_id
                  AND version = :version
            """)

            query_latest_only = text(f"""
                UPDATE "{table_name}"
                SET last_accessed_at = :last_accessed_at
                WHERE ingestion_id = :ingestion_id
                  AND is_latest = TRUE
            """)

            params_with_version = [
                {
                    "last_accessed_at": now,
                    "ingestion_id": self._extract_base_ingestion_id(ingestion_id),
                    "version": version,
                }
                for ingestion_id, version in ingestion_version_pairs
                if version is not None
            ]

            params_latest_only = [
                {
                    "last_accessed_at": now,
                    "ingestion_id": self._extract_base_ingestion_id(ingestion_id),
                }
                for ingestion_id, version in ingestion_version_pairs
                if version is None
            ]

            if params_with_version:
                self.db.execute(query_with_version, params_with_version)
                updated_any = True

            if params_latest_only:
                self.db.execute(query_latest_only, params_latest_only)
                updated_any = True

            if updated_any:
                self.db.commit()
            return True
        except Exception as e:
            logger.error(f"Error updating last_accessed_at timestamps: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    def update_kafka_published(
        self,
        document_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        kafka_published: bool = True,
    ) -> bool:
        """
        Update kafka_published flag for a document

        Args:
            document_id: Document identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            kafka_published: Kafka publish status

        Returns:
            bool: Success status
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            update_query = text(f"""
                UPDATE "{table_name}"
                SET kafka_published = :kafka_published,
                    updated_timestamp = :updated_timestamp
                WHERE document_id = :document_id
            """)

            self.db.execute(
                update_query,
                {
                    "document_id": document_id,
                    "kafka_published": kafka_published,
                    "updated_timestamp": datetime.utcnow(),
                },
            )

            self.db.commit()
            logger.debug(
                f"✅ Updated kafka_published={kafka_published} for document: {document_id}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Error updating kafka_published: {e}", exc_info=True)
            self.db.rollback()
            return False

    async def get_document_by_id(
        self,
        document_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
    ) -> dict[str, Any] | None:
        """
        Get latest version of a document by document_id

        Args:
            document_id: Document identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            Document record as dictionary or None if not found
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Query for latest version of this document
            query = text(f"""
                SELECT * FROM "{table_name}"
                WHERE document_id = :document_id AND is_latest = TRUE
                LIMIT 1
            """)

            result = self.db.execute(query, {"document_id": document_id}).fetchone()

            if result:
                return dict(result._mapping)
            return None

        except Exception as e:
            logger.error(f"Error getting document by ID: {e}", exc_info=True)
            return None

    async def mark_document_versions_non_latest(
        self,
        document_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
    ) -> bool:
        """
        Mark all versions of a document as is_latest=FALSE
        Used when creating a new version (amendment)

        Args:
            document_id: Document identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            True if successful
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Ensure table exists
            if not self.create_table_if_not_exists(table_name):
                logger.error(f"Failed to create or verify table {table_name}")
                return False

            # Mark all versions of this document as non-latest
            query = text(f"""
                UPDATE "{table_name}"
                SET is_latest = FALSE, updated_timestamp = :updated_timestamp
                WHERE document_id = :document_id
            """)

            self.db.execute(
                query,
                {
                    "document_id": document_id,
                    "updated_timestamp": datetime.utcnow(),
                },
            )
            self.db.commit()

            logger.info(f"Marked all versions of document {document_id} as non-latest")
            return True

        except Exception as e:
            logger.error(f"Error marking document versions as non-latest: {e}", exc_info=True)
            self.db.rollback()
            return False

    async def create_document_version_record(
        self,
        ingestion_id: str,
        document_id: str,
        tenant_id: str,
        filename: str,
        file_size: int,
        classification_context: str,
        language: str,
        minio_path: str,
        version: int,
        is_latest: bool,
        source_id: str | None = None,
        status: str = "PENDING",
    ) -> bool:
        """
        Create a new document version record

        Args:
            ingestion_id: Batch-level upload identifier
            document_id: Individual document identifier
            tenant_id: Tenant identifier
            filename: File name
            file_size: File size in bytes
            classification_context: Classification context
            language: Language code
            minio_path: Path in MinIO storage
            version: Version number
            is_latest: Whether this is the latest version
            source_id: Optional project/source identifier
            status: Document status

        Returns:
            True if successful
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Create table if not exists
            self.create_table_if_not_exists(table_name)

            # Insert new version record
            insert_query = text(f"""
                INSERT INTO "{table_name}" (
                    ingestion_id, document_id, file_name, version, is_latest, status, file_size,
                    minio_path, kafka_published, source_id, last_accessed_at,
                    created_timestamp, updated_timestamp
                ) VALUES (
                    :ingestion_id, :document_id, :file_name, :version, :is_latest, :status, :file_size,
                    :minio_path, :kafka_published, :source_id, :last_accessed_at,
                    :created_timestamp, :updated_timestamp
                )
            """)

            self.db.execute(
                insert_query,
                {
                    "ingestion_id": ingestion_id,
                    "document_id": document_id,
                    "file_name": filename,
                    "version": version,
                    "is_latest": is_latest,
                    "status": status,
                    "file_size": file_size,
                    "minio_path": minio_path,
                    "kafka_published": False,
                    "source_id": source_id,
                    "last_accessed_at": datetime.utcnow(),
                    "created_timestamp": datetime.utcnow(),
                    "updated_timestamp": datetime.utcnow(),
                },
            )

            self.db.commit()
            logger.info(
                f"Created document version record: document_id={document_id}, "
                f"version={version}, is_latest={is_latest} in {table_name}"
            )
            return True

        except Exception as e:
            logger.error(f"Error creating document version record: {e}", exc_info=True)
            self.db.rollback()
            return False

    async def update_document_version_status(
        self,
        document_id: str,
        version: int,
        tenant_id: str,
        classification_context: str,
        language: str,
        status: str,
        total_chunks: int | None = None,
        error_message: str | None = None,
        completed_timestamp: datetime | None = None,
    ) -> bool:
        """
        Update document version status after processing

        Args:
            document_id: Document identifier
            version: Version number
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            status: New status
            total_chunks: Number of chunks created
            error_message: Error message if failed
            completed_timestamp: Completion timestamp

        Returns:
            True if successful
        """
        try:
            table_name = get_table_name(tenant_id, classification_context, language, "Ingestions")

            # Build update query dynamically based on provided fields
            update_fields = ["status = :status", "updated_timestamp = :updated_timestamp"]
            params = {
                "document_id": document_id,
                "version": version,
                "status": status,
                "updated_timestamp": datetime.utcnow(),
            }

            if total_chunks is not None:
                update_fields.append("total_chunks = :total_chunks")
                params["total_chunks"] = total_chunks

            if error_message is not None:
                update_fields.append("error_message = :error_message")
                params["error_message"] = error_message

            if completed_timestamp is not None:
                update_fields.append("completed_timestamp = :completed_timestamp")
                params["completed_timestamp"] = completed_timestamp

            query = text(f"""
                UPDATE "{table_name}"
                SET {', '.join(update_fields)}
                WHERE document_id = :document_id AND version = :version
            """)

            self.db.execute(query, params)
            self.db.commit()

            logger.info(
                f"Updated document version status: document_id={document_id}, "
                f"version={version}, status={status}"
            )
            return True

        except Exception as e:
            logger.error(f"Error updating document version status: {e}", exc_info=True)
            self.db.rollback()
            return False

    def close(self):
        """Close database session"""
        self.db.close()
