"""Pytest configuration for enterprise-memory tests.

Sets required environment variables *before* any application module is imported
and provides a shared TestClient fixture with the startup DB migration mocked out
so that unit tests run without any external service dependencies.

Authentication
--------------
All protected endpoints now require a Keycloak JWT via ``get_token_claims``.
The ``client`` fixture overrides this dependency with a stub that returns a
predefined ``TokenClaims`` object, so existing integration tests continue to
pass without a real Keycloak server.  Security-specific tests live in
``test_keycloak_auth.py`` and exercise the real ``validate_token`` logic via mocks.
"""
import os
from unittest.mock import patch

# ---------------------------------------------------------------------------
# Environment variables
# ---------------------------------------------------------------------------
# These are applied at module-import time so that SQLAlchemy's create_engine
# (called when database.py is first imported) receives a valid URL string.
# SQLAlchemy engine creation is lazy – no real connection is attempted until a
# query is executed – so pointing at a non-running host is safe here.
_ENV_DEFAULTS: dict[str, str] = {
    "DATABASE_URL": "postgresql://test:test@localhost:5432/test_enterprise_memory",
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "test",
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "MILVUS_URL": "http://localhost:19530",
    "MILVUS_TOKEN": "test-token",
    "MINIO_ENDPOINT": "localhost:9000",
    "MINIO_ACCESS_KEY": "testkey",
    "MINIO_SECRET_KEY": "testsecret",
    "MINIO_BUCKET_DOCUMENTS": "test-documents",
    "MINIO_BUCKET_EMBEDDINGS": "test-embeddings",
    "MINIO_USE_SSL": "false",
    "REDIS_HOST": "localhost",
    "REDIS_PORT": "6379",
    "LITELLM_PROXY_URL": "http://localhost:4000",
    "LITELLM_API_KEY": "test-key",
    # Keycloak / JWT authentication
    "KEYCLOAK_URL": "https://reinventionai-sandbox.accenture.com/keycloak",
    "KEYCLOAK_REALM": "eng-sandbox1",
    "KEYCLOAK_CLIENT_ID": "ent-mem-backend-core",
    "KEYCLOAK_CLIENT_SECRET": "test-client-secret",
    "KEYCLOAK_VERIFY_SSL": "false",
    "DECISION_API_URL": "",
}
for _key, _value in _ENV_DEFAULTS.items():
    os.environ.setdefault(_key, _value)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
import pytest

# fastapi is imported lazily inside the ``client`` fixture so that component-only
# runs (e.g. tests/core) collect without fastapi/the full app stack installed.
# API/integration tests that use ``client`` still require fastapi (CI installs it).


# ---------------------------------------------------------------------------
# Auth stub — replaces Keycloak JWT validation during tests
# ---------------------------------------------------------------------------

def _stub_token_claims():
    """Return a fixed TokenClaims so tests don't need a real Keycloak token.

    Tests that specifically test JWT behaviour should override or not use the
    ``client`` fixture and instead call keycloak utilities directly with mocks.
    """
    from src.reinvention_ai_enterprise_memory.core.auth import TokenClaims
    return TokenClaims(
        realm_id="eng-sandbox1",
        user_id="test-user-sub",
        raw={
            "sub": "test-user-sub",
            "iss": "https://reinventionai-sandbox.accenture.com/keycloak/realms/eng-sandbox1",
            "aud": "ent-mem-backend-core",
            "preferred_username": "test.user",
        },
    )


@pytest.fixture(scope="session")
def client() -> "TestClient":  # type: ignore[name-defined]  # noqa: F821
    """
    Session-scoped FastAPI TestClient.

    The application startup event calls ``Base.metadata.create_all`` which
    requires a live PostgreSQL connection.  That call is mocked here so that
    the entire test suite can run without any external services.
    """
    from fastapi.testclient import TestClient
    from src.reinvention_ai_enterprise_memory.config.database import Base
    from src.reinvention_ai_enterprise_memory.app import app
    from src.reinvention_ai_enterprise_memory.core.auth import get_token_claims

    # Override JWT dependency so tests work without a real Keycloak server
    app.dependency_overrides[get_token_claims] = _stub_token_claims
    app.state.auth_shim_bypass = True

    with patch.object(Base.metadata, "create_all"):
        with TestClient(app) as test_client:
            yield test_client

    # Clean up overrides after the session
    app.dependency_overrides.clear()
    app.state.auth_shim_bypass = False
