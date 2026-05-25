"""
Unit tests for project initialization endpoint.

Endpoints under test:
    POST /v1/projects/init

Each test class isolates a single endpoint family.  External dependencies
(ProjectService, ProjectRepository) are mocked via ``unittest.mock.patch``
so that tests run without a live database, Milvus, or MinIO instance.

Additional coverage:
    TestProjectServiceRollback – verifies that ProjectService drops the orphaned
    Milvus collection when the PostgreSQL insert fails after collection creation.
"""

import random
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from src.reinvention_ai_enterprise_memory.models.project import (
    ProjectInitResponse,
)

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

TENANT_ID = "EMtenant1"
CLASSIFICATION_CONTEXT = "SOP"
LANGUAGE = "EN"
TRACE_ID = "test-trace-project-001"

SAMPLE_PROJECT_ID = f"PR_{random.randint(0,999999):06d}_{random.randint(0,99):02d}"
SAMPLE_COLLECTION = (
    f"{TENANT_ID}_{CLASSIFICATION_CONTEXT}_{LANGUAGE}_"
    f"{SAMPLE_PROJECT_ID}"
)
NOW = datetime.utcnow().isoformat()

# Header dicts reused across test classes
INIT_HEADERS = {
    "tenant-id": TENANT_ID,
    "classification-context": CLASSIFICATION_CONTEXT,
    "language": LANGUAGE,
    "trace-id": TRACE_ID,
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_project_response(**overrides) -> ProjectInitResponse:
    """Return a valid ``ProjectInitResponse`` instance, with optional field overrides."""
    defaults = dict(
        project_id=SAMPLE_PROJECT_ID,
        tenant_id=TENANT_ID,
        project_name="Test Project",
        description="A test project",
        classification_context=CLASSIFICATION_CONTEXT,
        language=LANGUAGE,
        milvus_collection_name=SAMPLE_COLLECTION,
        status="ACTIVE",
        message="Project 'Test Project' initialized successfully with dedicated Milvus collection",
        created_at=NOW,
        updated_at=NOW,
        metadata={
            "embedding_dimension": 1024,
            "project_id": SAMPLE_PROJECT_ID,
            "tenant_id": TENANT_ID,
        },
    )
    defaults.update(overrides)
    return ProjectInitResponse(**defaults)


# ---------------------------------------------------------------------------
# POST /v1/projects/init
# ---------------------------------------------------------------------------


class TestInitializeProject:
    """Tests for the POST /v1/projects/init endpoint."""

    @pytest.fixture(autouse=True)
    def setup(self, client):
        self.client = client

    # ── Happy path ────────────────────────────────────────────────────────

    def test_create_project_success_returns_200(self):
        """Valid request with all required headers returns 200 and project payload."""
        expected = _make_project_response()

        with patch(
            "src.reinvention_ai_enterprise_memory.app.ProjectService"
        ) as MockService:
            instance = MockService.return_value
            instance.initialize_project = AsyncMock(return_value=expected)

            response = self.client.post(
                "/v1/projects/init",
                headers=INIT_HEADERS,
                json={"project_name": "Test Project", "description": "A test project", "embedding_dimension": 1024},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["project_id"] == SAMPLE_PROJECT_ID
        assert data["project_name"] == "Test Project"
        assert data["tenant_id"] == TENANT_ID
        assert data["classification_context"] == CLASSIFICATION_CONTEXT
        assert data["language"] == LANGUAGE
        assert data["status"] == "ACTIVE"
        assert "milvus_collection_name" in data
        instance.close.assert_called_once()

    def test_create_project_custom_embedding_dimension_forwarded(self):
        """Custom ``embedding_dimension`` value is forwarded to the service."""
        expected = _make_project_response()

        with patch(
            "src.reinvention_ai_enterprise_memory.app.ProjectService"
        ) as MockService:
            instance = MockService.return_value
            instance.initialize_project = AsyncMock(return_value=expected)

            response = self.client.post(
                "/v1/projects/init",
                headers=INIT_HEADERS,
                json={"project_name": "Test Project", "embedding_dimension": 512},
            )

        assert response.status_code == 200
        call_kwargs = instance.initialize_project.call_args
        assert call_kwargs.kwargs["request"].embedding_dimension == 512

    # ── Duplicate project ─────────────────────────────────────────────────

    def test_duplicate_project_returns_409(self):
        """A project that already exists raises ValueError → 409 Conflict."""
        with patch(
            "src.reinvention_ai_enterprise_memory.app.ProjectService"
        ) as MockService:
            instance = MockService.return_value
            instance.initialize_project = AsyncMock(
                side_effect=ValueError(
                    "A project with name 'Test Project' already exists for "
                    f"tenant '{TENANT_ID}', context '{CLASSIFICATION_CONTEXT}', "
                    f"language '{LANGUAGE}'"
                )
            )

            response = self.client.post(
                "/v1/projects/init",
                headers=INIT_HEADERS,
                json={"project_name": "Test Project", "embedding_dimension": 1024},
            )

        assert response.status_code == 409
        assert "already exists" in response.json()["detail"]

    # ── FK / tenant-not-found ─────────────────────────────────────────────

    def test_fk_violation_returns_422(self):
        """
        ValueError containing 'does not exist in tenant_configs' maps to
        422 Unprocessable Entity (FK constraint violation).
        """
        with patch(
            "src.reinvention_ai_enterprise_memory.app.ProjectService"
        ) as MockService:
            instance = MockService.return_value
            instance.initialize_project = AsyncMock(
                side_effect=ValueError(
                    f"Cannot create project: tenant_id '{TENANT_ID}' with "
                    f"classification_context '{CLASSIFICATION_CONTEXT}' does not exist "
                    "in tenant_configs. Register the tenant configuration first."
                )
            )

            response = self.client.post(
                "/v1/projects/init",
                headers=INIT_HEADERS,
                json={"project_name": "Test Project", "embedding_dimension": 1024},
            )

        assert response.status_code == 422
        assert "does not exist in tenant_configs" in response.json()["detail"]

    # ── DB failure / rollback ─────────────────────────────────────────────

    def test_db_failure_after_milvus_creation_returns_500(self):
        """
        RuntimeError raised by the service (DB save failed; Milvus collection
        rolled back) → 500 Internal Server Error.
        """
        with patch(
            "src.reinvention_ai_enterprise_memory.app.ProjectService"
        ) as MockService:
            instance = MockService.return_value
            instance.initialize_project = AsyncMock(
                side_effect=RuntimeError(
                    "Failed to save project 'Test Project' to database. "
                    "Milvus collection has been rolled back."
                )
            )

            response = self.client.post(
                "/v1/projects/init",
                headers=INIT_HEADERS,
                json={"project_name": "Test Project", "embedding_dimension": 1024},
            )

        assert response.status_code == 500
        assert "Milvus collection has been rolled back" in response.json()["detail"]

    # ── Input validation ──────────────────────────────────────────────────

    def test_missing_tenant_id_header_returns_422(self):
        """Omitting the required ``tenant-id`` header returns 422."""
        headers = {k: v for k, v in INIT_HEADERS.items() if k != "tenant-id"}
        response = self.client.post(
            "/v1/projects/init",
            headers=headers,
            json={"project_name": "Test Project"},
        )
        assert response.status_code == 422

    def test_missing_language_header_returns_422(self):
        """Omitting the required ``language`` header returns 422."""
        headers = {k: v for k, v in INIT_HEADERS.items() if k != "language"}
        response = self.client.post(
            "/v1/projects/init",
            headers=headers,
            json={"project_name": "Test Project"},
        )
        assert response.status_code == 422

    def test_empty_project_name_returns_422(self):
        """Empty ``project_name`` violates ``min_length=1`` → 422."""
        response = self.client.post(
            "/v1/projects/init",
            headers=INIT_HEADERS,
            json={"project_name": ""},
        )
        assert response.status_code == 422

    def test_missing_project_name_returns_422(self):
        """Entirely missing ``project_name`` in request body → 422."""
        response = self.client.post(
            "/v1/projects/init",
            headers=INIT_HEADERS,
            json={"description": "No name provided"},
        )
        assert response.status_code == 422

    def test_missing_embedding_dimension_returns_422(self):
        """Omitting ``embedding_dimension`` returns 422 — it is required."""
        response = self.client.post(
            "/v1/projects/init",
            headers=INIT_HEADERS,
            json={"project_name": "Test Project"},
        )
        assert response.status_code == 422
        assert "embedding_dimension" in response.text


# ---------------------------------------------------------------------------
# ProjectService – rollback unit tests
# ---------------------------------------------------------------------------


class TestProjectServiceRollback:
    """
    Unit tests for the rollback logic inside ``ProjectService.initialize_project``.

    These tests exercise the service directly (not via HTTP) so they can verify
    that the Milvus collection is dropped when the PostgreSQL insert fails.
    """

    @pytest.mark.asyncio
    async def test_milvus_collection_dropped_when_db_insert_fails(self):
        """
        When ``ProjectRepository.create_project`` returns ``False`` (DB write
        failed) the service must drop the orphaned Milvus collection and raise
        ``RuntimeError``.
        """
        from src.reinvention_ai_enterprise_memory.services.project_service import (
            ProjectService,
        )
        from src.reinvention_ai_enterprise_memory.models.project import ProjectInitRequest

        request = ProjectInitRequest(project_name="Orphan Project", embedding_dimension=1024)

        with (
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.ProjectRepository"
            ) as MockRepo,
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.get_milvus_adapter"
            ) as mock_get_milvus,
        ):
            repo_instance = MockRepo.return_value
            repo_instance.check_duplicate_project.return_value = False
            # Simulate DB insert failure (returns False)
            repo_instance.create_project.return_value = False

            milvus_instance = MagicMock()
            milvus_instance.create_collection.return_value = True
            milvus_instance.drop_collection.return_value = True
            mock_get_milvus.return_value = milvus_instance

            service = ProjectService()
            with pytest.raises(RuntimeError, match="Milvus collection has been rolled back"):
                await service.initialize_project(
                    tenant_id=TENANT_ID,
                    classification_context=CLASSIFICATION_CONTEXT,
                    language=LANGUAGE,
                    request=request,
                    trace_id=TRACE_ID,
                )

            # Verify rollback was attempted
            milvus_instance.drop_collection.assert_called_once()

    @pytest.mark.asyncio
    async def test_runtime_error_raised_when_milvus_creation_fails(self):
        """
        When ``MilvusAdapter.create_collection`` returns ``False`` the service
        raises ``RuntimeError`` and no DB insert is attempted.
        """
        from src.reinvention_ai_enterprise_memory.services.project_service import (
            ProjectService,
        )
        from src.reinvention_ai_enterprise_memory.models.project import ProjectInitRequest

        request = ProjectInitRequest(project_name="Another Project", embedding_dimension=1024)

        with (
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.ProjectRepository"
            ) as MockRepo,
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.get_milvus_adapter"
            ) as mock_get_milvus,
        ):
            repo_instance = MockRepo.return_value
            repo_instance.check_duplicate_project.return_value = False

            milvus_instance = MagicMock()
            milvus_instance.create_collection.return_value = False
            mock_get_milvus.return_value = milvus_instance

            service = ProjectService()
            with pytest.raises(RuntimeError, match="Failed to create Milvus collection"):
                await service.initialize_project(
                    tenant_id=TENANT_ID,
                    classification_context=CLASSIFICATION_CONTEXT,
                    language=LANGUAGE,
                    request=request,
                    trace_id=TRACE_ID,
                )

            # DB insert must NOT have been called
            repo_instance.create_project.assert_not_called()

    @pytest.mark.asyncio
    async def test_value_error_raised_on_duplicate_project(self):
        """
        When ``ProjectRepository.check_duplicate_project`` returns ``True``
        the service raises ``ValueError`` before touching Milvus or the DB.
        """
        from src.reinvention_ai_enterprise_memory.services.project_service import (
            ProjectService,
        )
        from src.reinvention_ai_enterprise_memory.models.project import ProjectInitRequest

        request = ProjectInitRequest(project_name="Existing Project", embedding_dimension=1024)

        with (
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.ProjectRepository"
            ) as MockRepo,
            patch(
                "src.reinvention_ai_enterprise_memory.services.project_service.get_milvus_adapter"
            ) as mock_get_milvus,
        ):
            repo_instance = MockRepo.return_value
            repo_instance.check_duplicate_project.return_value = True

            milvus_instance = MagicMock()
            mock_get_milvus.return_value = milvus_instance

            service = ProjectService()
            with pytest.raises(ValueError, match="already exists"):
                await service.initialize_project(
                    tenant_id=TENANT_ID,
                    classification_context=CLASSIFICATION_CONTEXT,
                    language=LANGUAGE,
                    request=request,
                    trace_id=TRACE_ID,
                )

            # Neither Milvus creation nor DB insert should be called
            milvus_instance.create_collection.assert_not_called()
            repo_instance.create_project.assert_not_called()
