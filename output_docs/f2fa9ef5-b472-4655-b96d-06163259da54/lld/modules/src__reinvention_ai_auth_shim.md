# Module — `src/reinvention_ai_auth_shim` (LLD)

The `src/reinvention_ai_auth_shim` module delivers a turnkey authentication and authorization layer for FastAPI services, packaging JWT validation (JWKS fetch against Keycloak with caching), OAuth 2.0 token exchange, and a pluggable decision endpoint behind `AuthShimMiddleware`. Its public surface—nine exports including `validate_token`, `TokenClaims`, `check_decision`, and `build_token_claims`—is consumed by three dependents: `src/reinvention_ai_enterprise_memory`, its `core` submodule, and `tests`. This fan-in of 3 against a fan-out of 1 (to `src/reinvention_ai_enterprise_memory/utils` for event emission) positions the shim as a shared security foundation with controlled coupling; the single outbound dependency keeps side-effect surface narrow while the multiple inbound edges confirm that both the parent enterprise-memory service and its domain core rely on these primitives to secure HTTP endpoints.

The shim's responsibility spans token lifecycle (validation in `jwt_validator.py`, claim extraction in `models.py`) and request-time enforcement (middleware in `fastapi_adapter.py`, authorization logic in `decision_client.py`). By bundling bearer-token parsing, realm extraction via `extract_realm`, and decision-client integration into one cohesive module, the design trades a slightly wider public surface for plug-and-play auth that the enterprise-memory API can adopt without scattering token-handling code. The outbound call to `utils` event emitters ensures auth events feed into the broader telemetry stream, coupling the shim lightly to the parent system's observability layer.

For file-level detail—including `__init__.py` exports, `fastapi_adapter.py` middleware registration, and `requirements.txt` dependencies—consult the **Codebase Guide** entry for `src/reinvention_ai_auth_shim`.

_Domain hint: `Authentication and authorization (OIDC/JWT shim for enterprise AI memory services)`_

## Responsibility

Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token validation (JWKS fetch/caching against Keycloak), token-claim modeling, OAuth 2.0 token exchange, and a pluggable authorization `check_decision` layer behind an `AuthShimMiddleware` that enforces access control and attaches claims to request state. It is consumed by `src/reinvention_ai_enterprise_memory` and its `core` submodule (and exercised by `tests`) to secure enterprise-memory HTTP endpoints, and it emits auth events via `src/reinvention_ai_enterprise_memory/utils` event emitters.

## At a glance

| Dimension | Value |
|---|---|
| Files | 7 |
| Public surface | 9 symbol(s) |
| Collaborators | 4 |
| Fan-in | 3 module(s) |
| Fan-out | 1 module(s) |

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

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/core`](./src__reinvention_ai_enterprise_memory__core.md)
- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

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

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_auth_shim.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
