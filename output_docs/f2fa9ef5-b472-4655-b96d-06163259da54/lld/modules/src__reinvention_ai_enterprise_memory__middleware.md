# Module — `src/reinvention_ai_enterprise_memory/middleware` (LLD)

The `src/reinvocation_ai_enterprise_memory/middleware` module exposes four public symbols—`logging_middleware`, `RequestResponseLoggingMiddleware`, `ProjectManagementEventLoggingMiddleware`, and `MethodOneEventLoggingMiddleware`—that instrument HTTP traffic for observability across the enterprise memory service. With a fan-in of one and fan-out of one, this module sits cleanly between the parent `src/reinvocation_ai_enterprise_memory` package (which consumes it to wire middleware into the FastAPI application) and `src/reinvocation_ai_enterprise_memory/utils` (which supplies the event emission primitives that the middleware wraps). The tight coupling to `utils` reflects a deliberate layering: middleware classes compose logging utilities rather than duplicating side-effect logic, keeping the HTTP boundary code thin and the telemetry surface testable.

The dual-middleware pattern—one generic `RequestResponseLoggingMiddleware` plus two domain-specific variants for project management and Method One retrieval—signals that not all endpoints warrant the same instrumentation. By segregating logging concerns into dedicated middleware classes rather than scattering conditional logic through route handlers, the design preserves a clear separation between HTTP protocol machinery and business-domain events. The parent module's dependency on this middleware establishes it as an infrastructural collaborator invoked early in the request pipeline, while the absence of any other dependents confirms that these classes remain internal to the application composition root.

For the file manifest and detailed import graph, see the **Codebase Guide** entry for `src/reinvocation_ai_enterprise_memory/middleware`.

_Domain hint: `HTTP observability / request logging for an AI enterprise memory service`_

## Responsibility

Provides FastAPI/Starlette HTTP middleware for request/response logging and domain-specific event tracking across the enterprise memory application. Composes event emission utilities from the `utils` module to instrument general HTTP traffic as well as specialized flows for project management and Method One retrieval endpoints; consumed by the top-level `reinvention_ai_enterprise_memory` package to wire middleware into the app.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 4 symbol(s) |
| Collaborators | 2 |
| Fan-in | 1 module(s) |
| Fan-out | 1 module(s) |

## Public surface

- `logging_middleware`
- `RequestResponseLoggingMiddleware`
- `ProjectManagementEventLoggingMiddleware`
- `MethodOneEventLoggingMiddleware`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/middleware/__init__.py` | This file serves as the package initialization module for the middleware component, exposing the… | `logging_middleware` |
| `src/reinvention_ai_enterprise_memory/middleware/logging_middleware.py` | This file provides FastAPI/Starlette middleware classes for comprehensive HTTP request/response l… | `RequestResponseLoggingMiddleware`, `ProjectManagementEventLoggingMiddleware`, `MethodOneEventLoggingMiddleware` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__middleware.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
