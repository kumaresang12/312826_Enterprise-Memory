# Module — `src/reinvention_ai_auth_shim`

_Domain hint: `Authentication and authorization (OIDC/JWT shim for enterprise AI memory services)`_

## Responsibility

Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token validation (JWKS fetch/caching against Keycloak), token-claim modeling, OAuth 2.0 token exchange, and a pluggable authorization `check_decision` layer behind an `AuthShimMiddleware` that enforces access control and attaches claims to request state. It is consumed by `src/reinvention_ai_enterprise_memory` and its `core` submodule (and exercised by `tests`) to secure enterprise-memory HTTP endpoints, and it emits auth events via `src/reinvention_ai_enterprise_memory/utils` event emitters.

## Public surface

- `AuthShimMiddleware`
- `get_token_claims`
- `validate_token`
- `refresh_settings`
- `check_decision`
- `exchange_token`
- `TokenClaims`
- `extract_realm`
- `build_token_claims`

## Collaborators

- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory`
- `src/reinvention_ai_enterprise_memory/core`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_auth_shim/__init__.py` | This is the main package initialization file for the reinvention_ai_auth_shim library. It serves… | `decision_client`, `fastapi_adapter`, `jwt_validator`, … (+2) |
| `src/reinvention_ai_auth_shim/decision_client.py` | This file provides a decision client for authorization checks. It evaluates whether authenticated… | `check_decision` |
| `src/reinvention_ai_auth_shim/fastapi_adapter.py` | Provides FastAPI middleware and utilities for JWT bearer token authentication, enforcing access c… | `AuthShimMiddleware`, `get_token_claims` |
| `src/reinvention_ai_auth_shim/jwt_validator.py` | This file provides JWT token validation functionality for authentication, including fetching and… | `refresh_settings`, `validate_token` |
| `src/reinvention_ai_auth_shim/models.py` | Defines data structures and utilities for JWT token claim extraction and validation, providing a… | `TokenClaims`, `extract_realm`, `build_token_claims` |
| `src/reinvention_ai_auth_shim/requirements.txt` | Specifies the Python package dependencies required for the reinvention_ai_auth_shim standalone au… | — |
| `src/reinvention_ai_auth_shim/token_exchange.py` | Provides OAuth 2.0 token exchange functionality to exchange a subject token for a new access toke… | `exchange_token` |

---

See also: [Modules index](index.md) — every module in this run.
