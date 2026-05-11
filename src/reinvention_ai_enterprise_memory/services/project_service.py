"""
Project Service
Handles project initialization with dedicated Milvus collection provisioning
"""

import re
import random
import logging
from typing import Optional
from datetime import datetime

from src.reinvention_ai_enterprise_memory.repositories.project_repository import ProjectRepository
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.models.project import (
    ProjectInitRequest,
    ProjectInitResponse,
)

logger = logging.getLogger(__name__)

# Regex for the project ID format: PR_XXXXXX_XX (6 digits, 2 digits)
PROJECT_ID_PATTERN = re.compile(r'^PR_\d{6}_\d{2}$')


class ProjectInitRollbackError(ValueError):
    """Raised when project init fails after Milvus collection creation and rollback is attempted."""

    def __init__(self, message: str, milvus_collection_name: str):
        super().__init__(message)
        self.milvus_collection_name = milvus_collection_name


class ProjectInitRuntimeRollbackError(RuntimeError):
    """Raised when a non-duplicate project init failure triggers Milvus rollback."""

    def __init__(self, message: str, milvus_collection_name: str):
        super().__init__(message)
        self.milvus_collection_name = milvus_collection_name


class ProjectService:
    """Service for project initialization and management"""

    def __init__(self):
        self.project_repo = ProjectRepository()
        self.milvus = get_milvus_adapter()

    @staticmethod
    def _generate_project_id() -> str:
        """
        Generate a random project ID in the format PR_XXXXXX_XX.

        Returns:
            A string like 'PR_047231_13'
        """
        part1 = random.randint(0, 999999)
        part2 = random.randint(0, 99)
        return f"PR_{part1:06d}_{part2:02d}"

    @staticmethod
    def _is_valid_project_id(project_id: str) -> bool:
        """
        Validate that a project ID follows the PR_XXXXXX_XX format.

        Args:
            project_id: The project identifier to validate

        Returns:
            True if the format matches PR_XXXXXX_XX
        """
        return bool(PROJECT_ID_PATTERN.match(project_id))

    def _generate_collection_name(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        project_id: str
    ) -> str:
        """
        Generate a unique Milvus collection name for a project.
        Format: {tenant}_{ctx}_{lang}_PR_XXXXXX_XX
        e.g.:   EMtenant1_SOP_EN_PR_047231_13

        Replaces hyphens with underscores in tenant/context/language because
        Milvus collection names can only contain numbers, letters, and underscores.
        Must start with a letter or underscore.

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            project_id: Project identifier (PR_XXXXXX_XX format)

        Returns:
            Sanitized Milvus collection name
        """
        safe_tenant = tenant_id.replace("-", "_")
        safe_context = classification_context.replace("-", "_")
        safe_lang = language.replace("-", "_")

        collection_name = f"{safe_tenant}_{safe_context}_{safe_lang}_{project_id}"
        return collection_name

    async def initialize_project(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        request: ProjectInitRequest,
        trace_id: str,
    ) -> ProjectInitResponse:
        """
        Initialize a new project with a dedicated Milvus collection.

        Flow:
        1. Check for duplicate project (same name + tenant + context + language)
        2. Generate unique project_id and collection name
        3. Create Milvus collection (synchronous)
        4. Persist project record to PostgreSQL
        5. If DB insert fails, rollback by dropping the Milvus collection
        6. Return success response

        Args:
            tenant_id: Tenant identifier (from header)
            classification_context: Classification context (from header)
            language: Language code (from header)
            request: ProjectInitRequest with project details
            trace_id: Trace ID for request tracking

        Returns:
            ProjectInitResponse with project and collection details

        Raises:
            Exception if initialization fails
        """
        # Step 1: Check for duplicate project
        is_duplicate = self.project_repo.check_duplicate_project(
            project_name=request.project_name,
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language
        )

        if is_duplicate:
            raise ValueError(
                f"A project with name '{request.project_name}' already exists for "
                f"tenant '{tenant_id}', context '{classification_context}', "
                f"language '{language}'"
            )

        # Step 2: Resolve project_id — use caller-supplied value or generate PR-XXXX-XX
        if request.project_id:
            # Validate it follows the PR-XXXX-XX format
            if not self._is_valid_project_id(request.project_id):
                raise ValueError(
                    f"Invalid project_id '{request.project_id}': must follow the format "
                    f"PR_XXXXXX_XX (e.g. PR_123456_78)."
                )
            # Guard against duplicate project_id
            existing = self.project_repo.get_project_by_id(request.project_id)
            if existing:
                raise ValueError(
                    f"A project with project_id '{request.project_id}' already exists."
                )
            project_id = request.project_id
        else:
            # Auto-generate a unique PR-XXXX-XX identifier
            project_id = self._generate_project_id()
            max_retries = 10
            for _ in range(max_retries):
                existing = self.project_repo.get_project_by_id(project_id)
                if not existing:
                    break
                project_id = self._generate_project_id()
            else:
                raise RuntimeError(
                    "Failed to generate a unique project ID after multiple attempts. "
                    "Please try again."
                )

        collection_name = self._generate_collection_name(
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            project_id=project_id
        )

        logger.info(
            f"[trace_id={trace_id}] Initializing project: name={request.project_name}, "
            f"project_id={project_id}, collection={collection_name}"
        )

        # Step 3: Create Milvus collection (synchronous)
        dimension = request.embedding_dimension
        collection_created = self.milvus.create_collection(
            collection_name=collection_name,
            dimension=dimension,
            description=f"Project collection for {request.project_name} "
                        f"(tenant: {tenant_id}, context: {classification_context})"
        )

        if not collection_created:
            raise RuntimeError(
                f"Failed to create Milvus collection '{collection_name}' for project '{request.project_name}'"
            )

        logger.info(f"[trace_id={trace_id}] Milvus collection created: {collection_name}")

        # Step 4: Persist project record to PostgreSQL.
        # The DB-level partial unique index (uq_projects_active_name_tenant_context_language)
        # acts as the final guard against race-condition duplicates: if two concurrent requests
        # both passed the Step-1 check, only one INSERT will succeed; the other raises an
        # IntegrityError which the repository converts to ValueError.  We catch that here and
        # roll back the orphaned Milvus collection before re-raising so the caller receives a
        # clean 409 response with no leftover state.
        try:
            db_success = self.project_repo.create_project(
                project_id=project_id,
                project_name=request.project_name,
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                milvus_collection_name=collection_name,
                embedding_dimension=dimension,
                description=request.description
            )
        except ValueError as exc:
            # Duplicate detected at DB level (race condition) — roll back Milvus and propagate.
            logger.warning(
                f"[trace_id={trace_id}] Race-condition duplicate detected for project "
                f"'{request.project_name}'. Rolling back Milvus collection: {collection_name}"
            )
            dropped = self.milvus.drop_collection(collection_name)
            if not dropped:
                logger.error(
                    f"CRITICAL: Failed to drop orphaned Milvus collection {collection_name} "
                    f"after race-condition duplicate. Manual cleanup required."
                )
            raise ProjectInitRollbackError(
                message=(
                    f"{str(exc)} Milvus collection has been rolled back."
                ),
                milvus_collection_name=collection_name,
            ) from exc

        if not db_success:
            # Step 5: Rollback - drop orphaned Milvus collection
            logger.error(
                f"[trace_id={trace_id}] Failed to persist project to database. "
                f"Rolling back Milvus collection: {collection_name}"
            )
            dropped = self.milvus.drop_collection(collection_name)
            if not dropped:
                logger.error(
                    f"CRITICAL: Failed to drop orphaned Milvus collection {collection_name}. "
                    f"Manual cleanup required."
                )
            raise ProjectInitRuntimeRollbackError(
                message=(
                    f"Failed to save project '{request.project_name}' to database. "
                    f"Milvus collection has been rolled back."
                ),
                milvus_collection_name=collection_name,
            )

        logger.info(f"[trace_id={trace_id}] Project persisted to database: {project_id}")

        # Step 6: Build and return response
        now = datetime.utcnow().isoformat()
        return ProjectInitResponse(
            project_id=project_id,
            project_name=request.project_name,
            tenant_id=tenant_id,
            classification_context=classification_context,
            language=language,
            milvus_collection_name=collection_name,
            status="ACTIVE",
            description=request.description,
            created_at=now,
            updated_at=now,
            message=f"Project '{request.project_name}' initialized successfully with dedicated Milvus collection",
            metadata={
                "embedding_dimension": dimension,
                "project_id": project_id,
                "tenant_id": tenant_id
            }
        )

    def close(self):
        """Close resources"""
        try:
            self.project_repo.close()
        except Exception as e:
            logger.error(f"Error closing project service: {str(e)}")
