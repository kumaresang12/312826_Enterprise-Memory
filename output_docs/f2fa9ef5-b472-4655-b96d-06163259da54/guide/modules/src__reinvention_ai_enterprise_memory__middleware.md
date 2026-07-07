# Module — `src/reinvention_ai_enterprise_memory/middleware`

_Domain hint: `HTTP observability / request logging for an AI enterprise memory service`_

## Responsibility

Provides FastAPI/Starlette HTTP middleware for request/response logging and domain-specific event tracking across the enterprise memory application. Composes event emission utilities from the `utils` module to instrument general HTTP traffic as well as specialized flows for project management and Method One retrieval endpoints; consumed by the top-level `reinvention_ai_enterprise_memory` package to wire middleware into the app.

## Public surface

- `logging_middleware`
- `RequestResponseLoggingMiddleware`
- `ProjectManagementEventLoggingMiddleware`
- `MethodOneEventLoggingMiddleware`

## Collaborators

- `src/reinvention_ai_enterprise_memory/utils`
- `src/reinvention_ai_enterprise_memory`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/middleware/__init__.py` | This file serves as the package initialization module for the middleware component, exposing the… | `logging_middleware` |
| `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py` | This file provides FastAPI/Starlette middleware classes for comprehensive HTTP request/response l… | `RequestResponseLoggingMiddleware`, `ProjectManagementEventLoggingMiddleware`, `MethodOneEventLoggingMiddleware` |

---

See also: [Modules index](index.md) — every module in this run.
