# `GET` `/metrics/cache`

_Source: `src/reinvention_ai_enterprise_memory/app.py:2419` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::cache_metrics`_

**Cache metrics endpoint**

Returns performance metrics for the cache including:
    - Cache hit rate
    - Cache miss rate
    - Average latencies
    - Operation counts
    
    If tenant_id header is provided, returns tenant-specific metrics.
    Otherwise, returns global metrics for all tenants.
    
    These metrics are useful for monitoring cache effectiveness and
    tuning cache configuration.

**Tags:** `metrics`

## Parameters

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `tenant_id` | `header` | `Optional[str]` | no | `None` | — |
| `trace_id` | `header` | `str | None` | no | `None` | — |
| `x_product_caller` | `header` | `str | None` | no | `None` | — |
| `x_transaction_id` | `header` | `str | None` | no | `None` | — |

## Responses

| Status | Type | Description |
|---|---|---|
| `200` | — | Successful response |
| `500` | — | Internal server error |

## Raised exceptions
- `HTTPException(500)`

---

See also: [Sequence flow](../../flows/get__metrics_cache.md) — call-graph walk from this handler with participant attribution.
