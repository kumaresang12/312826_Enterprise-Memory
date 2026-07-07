# code-analyser-repo-dtzxi3xl — Data Flows

This page traces the five highest-traffic request paths through the system, surfacing the call chain from route handler to persistence layer. All entry points reside in `src/reinvention_ai_enterprise_memory/app.py`, where handlers like `create_ingestion` and `initialize_project` act as the HTTP boundary before fanning into service-layer logic. The substrate shows zero middleware registrations, meaning auth, logging, and error-shaping happen either within handlers or in a lower ASGI/WSGI layer not reflected here; that absence narrows the debugging surface for cross-cutting concerns but also risks handler duplication of policy code.

Each traced flow spans roughly 24 steps with moderate confidence, suggesting either deep call stacks or instrumentation that captures framework plumbing alongside application hops. The ingestion flows—`POST /v1/ingestions` and `GET /v1/ingestions/{ingestion_id}`—likely traverse persistence adapters and asynchronous queueing, while `POST /v1/projects/init` implies setup orchestration that touches configuration, storage provisioning, and metadata writes. Notably `GET /metrics/cache` and `POST /metrics/cache/reset` remain self-contained in the app module, hinting at in-process metric state rather than external telemetry stores.

For concrete path definitions, route bindings, and handler-service wiring, see the **Codebase Guide – HTTP Routes** page; for middleware extension points and observability hooks consult **Operations – Telemetry**.

_Showing the 5 longest flows of 7 detected._

### `GET /metrics/cache`

Entry point: `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` · 24 step(s) · confidence 0.60

| Depth | Caller | Callee |
|---|---|---|
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `get` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `identifier` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `ID` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `validate_tenant_id` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `validate_trace_id` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::cache_metrics` | `validate_product_caller` |
| … | _and 12 more steps_ | |


### `GET /v1/ingestions/{ingestion_id}`

Entry point: `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` · 24 step(s) · confidence 0.60

| Depth | Caller | Callee |
|---|---|---|
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `headers` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `version` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `status` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `uuid4` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `validate_ingestion_id` |
| … | _and 12 more steps_ | |


### `POST /metrics/cache/reset`

Entry point: `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` · 24 step(s) · confidence 0.60

| Depth | Caller | Callee |
|---|---|---|
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `post` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `identifier` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `ID` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_tenant_id` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_trace_id` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_product_caller` |
| … | _and 12 more steps_ | |


### `POST /v1/ingestions`

Entry point: `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` · 24 step(s) · confidence 0.60

| Depth | Caller | Callee |
|---|---|---|
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `post` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `File` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `file` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `ID` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `identifier` |
| … | _and 12 more steps_ | |


### `POST /v1/projects/init`

Entry point: `src/reinvention_ai_enterprise_memory/app.py::initialize_project` · 24 step(s) · confidence 0.60

| Depth | Caller | Callee |
|---|---|---|
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `post` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Depends` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `ID` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `context` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `code` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `Header` |
| 1 | `src/reinvention_ai_enterprise_memory/app.py::initialize_project` | `identifier` |
| … | _and 12 more steps_ | |



---

**Related surfaces.** [Workflows (full sequence diagrams)](../workflows/index.md) · [Reference (per-route detail)](../reference/index.md)
