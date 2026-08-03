"""
Repository for project database operations
Handles CRUD operations for the projects table
"""

from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from typing import Optional, List, Dict, Any
from datetime import datetime
import os
import logging
from threading import Lock

from src.reinvention_ai_enterprise_memory.config.database import (
    APP_DB_SCHEMA,
    SessionLocal,
    ProjectsTable,
)

logger = logging.getLogger(__name__)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class ProjectRepository:
    """Repository for project operations"""

    _schema_ready: bool = False
    _schema_lock: Lock = Lock()

    def __init__(self):
        self.db: Session = SessionLocal()
        if _env_bool("PROJECT_RUNTIME_SCHEMA_SYNC", True):
            self._ensure_project_purge_columns_once()

        if not self._has_required_project_columns():
            raise RuntimeError(
                "Projects schema is missing required columns (project_status, purged_at). "
                "Run migrations/startup schema sync, or enable PROJECT_RUNTIME_SCHEMA_SYNC=true."
            )

    def _ensure_project_purge_columns_once(self) -> None:
        if ProjectRepository._schema_ready:
            return
        with ProjectRepository._schema_lock:
            if ProjectRepository._schema_ready:
                return
            if self._ensure_project_purge_columns():
                ProjectRepository._schema_ready = True

    @staticmethod
    def _is_safe_identifier(value: str) -> bool:
        return bool(value) and value.replace("_", "").isalnum()

    def _resolve_table_schemas(self, table_name: str) -> list[str]:
        """Resolve table schema constrained to configured app schema."""
        try:
            rows = self.db.execute(
                text(
                    """
                    SELECT table_schema
                    FROM information_schema.tables
                    WHERE table_name = :table_name
                      AND table_schema = :table_schema
                    """
                ),
                {"table_name": table_name, "table_schema": APP_DB_SCHEMA},
            ).fetchall()
            schemas = [row[0] for row in rows if self._is_safe_identifier(row[0])]
            return schemas
        except Exception:
            logger.warning("Failed resolving schemas for table %s", table_name, exc_info=True)
            return []

    def _resolve_table_schema(self, table_name: str) -> str | None:
        """Resolve schema for a table constrained to configured app schema."""
        schemas = self._resolve_table_schemas(table_name)
        return schemas[0] if schemas else None

    def _table_exists_in_schema(self, table_name: str, schema_name: str) -> bool:
        try:
            exists = self.db.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.tables
                        WHERE table_schema = :table_schema
                          AND table_name = :table_name
                    )
                    """
                ),
                {"table_schema": schema_name, "table_name": table_name},
            ).scalar()
            return bool(exists)
        except Exception:
            logger.warning(
                "Failed checking table existence for %s.%s",
                schema_name,
                table_name,
                exc_info=True,
            )
            return False

    def _has_required_project_columns(self) -> bool:
        """Return True when projects table has required lifecycle columns."""
        try:
            schema_names: list[str] = []
            if self._is_safe_identifier(APP_DB_SCHEMA) and self._table_exists_in_schema(
                "em_projects", APP_DB_SCHEMA
            ):
                schema_names.append(APP_DB_SCHEMA)

            if not schema_names:
                schema_names = self._resolve_table_schemas("em_projects")
            if not schema_names:
                return False

            for schema_name in schema_names:
                rows = self.db.execute(
                    text(
                        """
                        SELECT column_name
                        FROM information_schema.columns
                        WHERE table_schema = :table_schema
                          AND table_name = 'em_projects'
                          AND column_name IN ('project_status', 'purged_at')
                        """
                    ),
                    {"table_schema": schema_name},
                ).fetchall()
                available = {row[0] for row in rows}
                if {"project_status", "purged_at"}.issubset(available):
                    return True
            return False
        except Exception:
            logger.warning("Failed validating projects schema columns", exc_info=True)
            return False

    def _ensure_project_purge_columns(self) -> bool:
        """Migration-safe project schema alignment for purge lifecycle fields."""
        schema_names: list[str] = []
        if self._is_safe_identifier(APP_DB_SCHEMA) and self._table_exists_in_schema(
            "em_projects", APP_DB_SCHEMA
        ):
            schema_names.append(APP_DB_SCHEMA)

        if not schema_names:
            schema_names = self._resolve_table_schemas("em_projects")
        if not schema_names:
            logger.warning("Projects table not found while ensuring project purge columns")
            return False

        updated_any = False
        for schema_name in schema_names:
            try:
                self.db.execute(
                    text(
                        f"""
                        DO $$
                        BEGIN
                            IF EXISTS (
                                SELECT 1
                                FROM information_schema.columns
                                WHERE table_schema = '{schema_name}'
                                  AND table_name = 'em_projects'
                                  AND column_name = 'status'
                            )
                            AND NOT EXISTS (
                                SELECT 1
                                FROM information_schema.columns
                                WHERE table_schema = '{schema_name}'
                                  AND table_name = 'em_projects'
                                  AND column_name = 'project_status'
                            ) THEN
                                ALTER TABLE "{schema_name}".em_projects RENAME COLUMN status TO project_status;
                            END IF;
                        END
                        $$;
                        """
                    )
                )
                self.db.execute(
                    text(
                        f"""
                        ALTER TABLE "{schema_name}".em_projects
                        ADD COLUMN IF NOT EXISTS project_status VARCHAR DEFAULT 'ACTIVE',
                        ADD COLUMN IF NOT EXISTS purged_at TIMESTAMP;
                        """
                    )
                )
                self.db.commit()
                updated_any = True
            except Exception:
                self.db.rollback()
                logger.warning(
                    "Failed ensuring projects schema for purge in schema %s",
                    schema_name,
                    exc_info=True,
                )

        return updated_any

    def create_project(
        self,
        project_id: str,
        project_name: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        milvus_collection_name: str,
        embedding_dimension: int = 1024,
        description: Optional[str] = None
    ) -> bool:
        """
        Create a new project record in the database.

        Args:
            project_id: Unique project identifier
            project_name: Name of the project
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            milvus_collection_name: Name of the dedicated Milvus collection
            embedding_dimension: Embedding vector dimension (default 1024)
            description: Optional project description

        Returns:
            True if successful, False otherwise
        """
        try:
            now = datetime.utcnow()

            project = ProjectsTable(
                project_id=project_id,
                project_name=project_name,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                milvus_collection_name=milvus_collection_name,
                embedding_dimension=embedding_dimension,
                project_status="ACTIVE",
                description=description,
                created_at=now,
                updated_at=now
            )

            self.db.add(project)
            self.db.commit()
            logger.info(f"Project created in database: {project_id} -> {milvus_collection_name}")
            return True

        # Catch FK violations from the tenant_configs foreign key constraint separately
        # so callers receive a clear error instead of a silent False
        except IntegrityError as e:
            self.db.rollback()
            error_msg = str(e.orig) if e.orig else str(e)
            # Surface foreign key violations with an actionable message
            if "fk_projects_tenant" in error_msg or "foreign key" in error_msg.lower():
                logger.error(
                    f"FK violation creating project '{project_id}': "
                    f"(tenant_id='{tenant_id}', classification_context='{classification_context}') "
                    f"does not exist in em_tenant_configs."
                )
                raise ValueError(
                    f"Cannot create project: tenant_id '{tenant_id}' with "
                    f"classification_context '{classification_context}' does not exist "
                    f"in em_tenant_configs. Register the tenant configuration first."
                ) from e
            # Surface unique-constraint violations (race-condition duplicate) with a
            # clear message so the service layer can roll back Milvus and return 409.
            if "uq_projects_active_name_tenant_context_language" in error_msg or (
                "unique" in error_msg.lower() and "project" in error_msg.lower()
            ):
                logger.warning(
                    f"Unique constraint violation creating project '{project_name}' for "
                    f"tenant '{tenant_id}' — concurrent duplicate detected."
                )
                raise ValueError(
                    f"A project with name '{project_name}' already exists for "
                    f"tenant '{tenant_id}', context '{classification_context}', "
                    f"language '{language}'"
                ) from e
            logger.error(f"Integrity error creating project: {error_msg}", exc_info=True)
            raise

        except Exception as e:
            logger.error(f"Error creating project: {str(e)}", exc_info=True)
            try:
                self.db.rollback()
            except Exception as rollback_error:
                logger.error(f"Failed to rollback transaction: {str(rollback_error)}", exc_info=True)
            return False

    def get_project_by_id(self, project_id: str) -> Optional[ProjectsTable]:
        """
        Get a project by its project_id.

        Args:
            project_id: Project identifier

        Returns:
            ProjectsTable ORM object or None if not found
        """
        try:
            project = self.db.query(ProjectsTable).filter(
                ProjectsTable.project_id == project_id
            ).first()

            return project

        except Exception as e:
            logger.error(f"Error getting project {project_id}: {str(e)}", exc_info=True)
            return None

    def get_projects_by_tenant(
        self,
        tenant_id: str,
        status: Optional[str] = None
    ) -> List[ProjectsTable]:
        """
        Get all projects for a tenant, optionally filtered by status.

        Args:
            tenant_id: Tenant identifier
            status: Optional status filter (e.g., 'ACTIVE')

        Returns:
            List of ProjectsTable ORM objects
        """
        try:
            query = self.db.query(ProjectsTable).filter(
                ProjectsTable.tenant_id == tenant_id
            )

            if status:
                query = query.filter(ProjectsTable.project_status == status)

            query = query.order_by(ProjectsTable.created_at.desc())
            return query.all()

        except Exception as e:
            logger.error(f"Error listing projects for tenant {tenant_id}: {str(e)}", exc_info=True)
            return []

    def get_active_projects_older_than(self, cutoff_utc: datetime, limit: int = 100) -> List[ProjectsTable]:
        """Return ACTIVE projects older than a UTC cutoff."""
        try:
            query = (
                self.db.query(ProjectsTable)
                .filter(
                    ProjectsTable.project_status == "ACTIVE",
                    ProjectsTable.purged_at.is_(None),
                    ProjectsTable.created_at <= cutoff_utc,
                )
                .order_by(ProjectsTable.created_at.asc())
                .limit(limit)
            )
            return query.all()
        except Exception as e:
            logger.error(
                f"Error loading purge candidates older than {cutoff_utc}: {str(e)}",
                exc_info=True,
            )
            return []

    def mark_project_purged(self, project_id: str) -> bool:
        """Mark project_status as PURGED and capture purge timestamp."""
        try:
            now = datetime.utcnow()
            updated_rows = (
                self.db.query(ProjectsTable)
                .filter(ProjectsTable.project_id == project_id)
                .update(
                    {
                        ProjectsTable.project_status: "PURGED",
                        ProjectsTable.purged_at: now,
                        ProjectsTable.updated_at: now,
                    }
                )
            )
            self.db.commit()
            return updated_rows > 0
        except Exception as e:
            logger.error(f"Error marking project as PURGED for {project_id}: {str(e)}", exc_info=True)
            self.db.rollback()
            return False

    def check_duplicate_project(
        self,
        project_name: str,
        tenant_id: str,
        classification_context: str,
        language: str
    ) -> bool:
        """
        Check if a project with the same name, tenant, context, and language already exists.

        Args:
            project_name: Project name
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code

        Returns:
            True if duplicate exists, False otherwise
        """
        try:
            existing = self.db.query(ProjectsTable).filter(
                ProjectsTable.project_name == project_name,
                ProjectsTable.tenant_id == tenant_id,
                ProjectsTable.classification_context == classification_context,
                ProjectsTable.language == language,
                ProjectsTable.project_status == "ACTIVE"
            ).first()

            return existing is not None

        except Exception as e:
            logger.error(f"Error checking duplicate project: {str(e)}", exc_info=True)
            raise

    def get_collection_name_by_project_id(self, project_id: str) -> Optional[str]:
        """
        Resolve project_id to its Milvus collection name.
        Only returns collection names for ACTIVE projects.

        Args:
            project_id: Project identifier

        Returns:
            Milvus collection name or None if not found / inactive
        """
        try:
            project = self.db.query(ProjectsTable).filter(
                ProjectsTable.project_id == project_id,
                ProjectsTable.project_status == "ACTIVE"
            ).first()

            if not project:
                logger.warning(f"No active project found for project_id: {project_id}")
                return None

            return project.milvus_collection_name

        except Exception as e:
            logger.error(f"Error resolving collection name for project {project_id}: {str(e)}", exc_info=True)
            return None

    def get_embedding_dimension_by_project_id(
        self,
        project_id: str,
        tenant_id: Optional[str] = None,
        classification_context: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Optional[int]:
        """
        Resolve project_id to its embedding dimension for ACTIVE projects.

        Optional tenant/context/language filters ensure project scope validation.

        Args:
            project_id: Project identifier
            tenant_id: Optional tenant scope
            classification_context: Optional context scope
            language: Optional language scope

        Returns:
            Embedding dimension or None if not found / inactive / invalid.
        """
        try:
            query = self.db.query(ProjectsTable).filter(
                ProjectsTable.project_id == project_id,
                ProjectsTable.project_status == "ACTIVE",
            )

            if tenant_id is not None:
                query = query.filter(ProjectsTable.tenant_id == tenant_id)
            if classification_context is not None:
                query = query.filter(ProjectsTable.classification_context == classification_context)
            if language is not None:
                query = query.filter(ProjectsTable.language == language)

            project = query.first()
            if not project:
                logger.warning(
                    "No active project found for embedding dimension lookup: project_id=%s",
                    project_id,
                )
                return None

            return int(project.embedding_dimension)
        except Exception as e:
            logger.error(
                "Error resolving embedding dimension for project %s: %s",
                project_id,
                str(e),
                exc_info=True,
            )
            return None

    def close(self):
        """Close the database session"""
        try:
            self.db.close()
        except Exception as e:
            logger.error(f"Error closing database session: {str(e)}")
