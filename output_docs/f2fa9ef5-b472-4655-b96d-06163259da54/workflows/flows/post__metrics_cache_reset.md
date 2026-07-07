# Sequence flow — `POST` `/metrics/cache/reset`

_Source: `src/reinvention_ai_enterprise_memory/app.py:2489` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics`_

11 rendered call-graph hop(s) from `reset_cache_metrics` (flow has 24 raw step(s) at depths up to 2; 12 filtered as decorators, builtins, helpers, or self-edges). Weakest step confidence 0.50.

**Participants:** Client → API → fn: reset_cache_metrics → Module: reinvention_ai_enterprise_memory → fn: get_cache_metrics_tracker → fn: CacheMetricsTracker

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API
    participant fn_reset_cache_metrics as fn: reset_cache_metrics
    participant Module_reinvention_ai_enterprise_memory as Module: reinvention_ai_enterprise_memory
    participant fn_get_cache_metrics_tracker as fn: get_cache_metrics_tracker
    participant fn_CacheMetricsTracker as fn: CacheMetricsTracker

    Client->>API: POST /metrics/cache/reset
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: identifier() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: validate_tenant_id() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: validate_trace_id() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: validate_product_caller() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: validate_optional_identifier() (?)
    fn_reset_cache_metrics->>fn_get_cache_metrics_tracker: get_cache_metrics_tracker()
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: reset_tenant_metrics() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: reset_metrics() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: global() (?)
    fn_reset_cache_metrics->>Module_reinvention_ai_enterprise_memory: codes() (?)
    fn_get_cache_metrics_tracker->>fn_CacheMetricsTracker: CacheMetricsTracker()
    API-->>Client: response

    %% confidence per step: [0.5, 0.5, 0.5, 0.5, 0.5, 1.0, 0.5, 0.5, 0.5, 0.5, 0.85]
```

## Step-by-step (raw call edges)

Every call edge the static-analysis pass identified for this handler, including ones the diagram suppressed as noise (HTTP-verb decorators, Python builtins, helpers like `Depends`/`Field`, common collection methods, and self-edges). The `Resolved` column tells you whether the callee was matched to a real chunk in this codebase.

| # | Depth | Caller | Callee | Participant | Resolved | Confidence | Source |
|---|---|---|---|---|---|---|---|
| 1 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `post` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2489` |
| 2 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:2490` |
| 3 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2491` |
| 4 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2492` |
| 5 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2493` |
| 6 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2496` |
| 7 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `identifier` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2497` |
| 8 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `Header` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2499` |
| 9 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `ID` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2500` |
| 10 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_tenant_id` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2514` |
| 11 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_trace_id` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2516` |
| 12 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_product_caller` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2517` |
| 13 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `validate_optional_identifier` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2519` |
| 14 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::get_cache_metrics_tracker` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:2524` |
| 15 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `reset_tenant_metrics` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2527` |
| 16 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `reset_metrics` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2530` |
| 17 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `global` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2531` |
| 18 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `utcnow` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2535` |
| 19 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `isoformat` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2535` |
| 20 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `codes` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2541` |
| 21 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `error` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2544` |
| 22 | 1 | `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics` | `HTTPException` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2545` |
| 23 | 2 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::get_cache_metrics_tracker` | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::get_cache_metrics_tracker` | `src` | yes | 0.85 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:327` |
| 24 | 2 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::get_cache_metrics_tracker` | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py::CacheMetricsTracker` | `src` | yes | 0.85 | `src/reinvention_ai_enterprise_memory/utils/cache_metrics.py:334` |

---

See also: [API reference](../../api-reference/routes/post__metrics_cache_reset.md) — request / response schema, parameters, and OpenAPI fragment.
