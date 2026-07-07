# Module — `tests`

_Domain hint: `Test/QA suite for an enterprise AI memory and document ingestion platform with authentication`_

> ⚠️ This module summary is **degraded** — produced without a real LLM response. Treat the responsibility line as a heuristic.

## Responsibility

Provides the pytest-based test suite for the reinvention AI enterprise memory system, covering unit tests for services (Method One selection, LiteLLM embedding, project initialization, purge, MMD context routing), integration tests for FastAPI endpoints (health checks, document ingestion, multipart file uploads, project endpoints), and authentication tests for the Keycloak-based JWT auth shim. Uses `conftest.py` to expose shared fixtures (`client`, `_stub_token_claims`) that mock authentication and database dependencies for isolated testing. Exercises code across `src/reinvention_ai_enterprise_memory` (app, services, models, utils, core processors, config) and `src/reinvention_ai_auth_shim` (jwt_validator, fastapi_adapter).

## Public surface

- `client`
- `_stub_token_claims`
- `test_health_check`
- `test_create_ingestion`
- `test_get_ingestion_status`
- `test_single_file_ingestion`
- `test_batch_file_ingestion`
- `test_batch_with_flag`
- `test_error_handling`
- `TestValidateToken`
- `TestExchangeToken`
- `TestCheckDecision`
- `TestEndpointProtection`
- `TestMiddlewareExemptions`
- `TestInitializeProject`
- `TestProjectServiceRollback`
- `_make_fake_jwt`
- `_make_project_response`
- `create_sample_files`

## Collaborators

- `src/reinvention_ai_enterprise_memory`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/config`
- `src/reinvention_ai_enterprise_memory/models`
- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory/core`
- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_auth_shim`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `tests/__init__.py` | This is an empty Python package initializer file that marks the 'tests' directory as a Python pac… | — |
| `tests/conftest.py` | Provides pytest fixtures for testing the reinvention AI enterprise memory application. Sets up a… | `_stub_token_claims`, `client` |
| `tests/test_api.py` | This file contains integration tests for the Enterprise Memory ETL System API, verifying health c… | `test_health_check`, `test_create_ingestion`, `test_get_ingestion_status`, … (+1) |
| `tests/test_api_multipart.py` | Test suite for multipart file upload API endpoints, validating single file ingestion, batch file… | `create_sample_files`, `test_single_file_ingestion`, `test_batch_file_ingestion`, … (+4) |
| `tests/test_keycloak_auth.py` | This file contains comprehensive unit tests for Keycloak-based JWT authentication, token validati… | `_make_fake_jwt`, `TestValidateToken`, `TestExchangeToken`, … (+3) |
| `tests/test_litellm_embedding_service.py` | This test file contains unit tests for the LiteLLMEmbeddingService, verifying its behavior for ba… | — |
| `tests/test_method_one_selection_service.py` | This test file validates the Method One selection service functionality, including LLM response p… | — |
| `tests/test_mmd_context_routing.py` | Test file that verifies the routing behavior of MMD (Multi-Modal Data) context classification, sp… | — |
| `tests/test_project_endpoints.py` | Test suite for project initialization endpoints and service logic, validating HTTP status codes,… | `_make_project_response`, `TestInitializeProject`, `TestProjectServiceRollback` |
| `tests/test_purge_service.py` | (no purpose returned) | — |

---

See also: [Modules index](index.md) — every module in this run.
