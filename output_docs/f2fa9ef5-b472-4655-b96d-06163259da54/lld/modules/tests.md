# Module — `tests` (LLD)

The `tests` module sits outside the production source tree as a pure leaf module with zero fan-in and fan-out of 8, exercising the entire stack from `src/reinvention_ai_enterprise_memory` (including `services`, `core/processors`, `config`, `models`, `utils`) down to the `src/reinvention_ai_auth_shim` Keycloak adapter. Its responsibility spans pytest-based unit tests for service-layer components—Method One selection, LiteLLM embedding, project lifecycle, MMD context routing—and integration tests for FastAPI endpoints covering health checks, document ingestion (`test_create_ingestion`, `test_get_ingestion_status`), multipart uploads (`test_single_file_ingestion`, `test_batch_file_ingestion`), and JWT validation (`TestValidateToken`, `TestExchangeToken`, `TestCheckDecision`). Shared fixtures like `client` and `_stub_token_claims` live in `conftest.py`, mocking authentication and database state to enforce isolation.

The public surface enumerates 19 exported symbols, mixing fixtures, test functions, and test classes, which signals that downstream test discovery tooling or CI pipelines may import these directly—unusual for a test module but pragmatic if plugins or test-runner extensions need programmatic access. The module shows one degraded file, indicating partial parse failures that may hide additional test cases or fixture logic from static analysis; reviewers should verify that `pytest --collect-only` reports the expected count.

For file-level detail—including which test file covers multipart endpoints versus service-layer units—consult the **Codebase Guide entry for `tests`**, which enumerates all ten test files and their individual purposes.

_Domain hint: `Test/QA suite for an enterprise AI memory and document ingestion platform with authentication`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

Provides the pytest-based test suite for the reinvention AI enterprise memory system, covering unit tests for services (Method One selection, LiteLLM embedding, project initialization, purge, MMD context routing), integration tests for FastAPI endpoints (health checks, document ingestion, multipart file uploads, project endpoints), and authentication tests for the Keycloak-based JWT auth shim. Uses `conftest.py` to expose shared fixtures (`client`, `_stub_token_claims`) that mock authentication and database dependencies for isolated testing. Exercises code across `src/reinvention_ai_enterprise_memory` (app, services, models, utils, core processors, config) and `src/reinvention_ai_auth_shim` (jwt_validator, fastapi_adapter).

## At a glance

| Dimension | Value |
|---|---|
| Files | 10 |
| Public surface | 19 symbol(s) |
| Collaborators | 8 |
| Fan-in | 0 module(s) |
| Fan-out | 8 module(s) |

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

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_auth_shim`](./src__reinvention_ai_auth_shim.md)
- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/config`](./src__reinvention_ai_enterprise_memory__config.md)
- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)
- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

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
| `tests/test_purge_service.py` ⚠️ | (no purpose returned) | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/tests.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
