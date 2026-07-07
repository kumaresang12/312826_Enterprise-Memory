# `POST` `/metrics/cache/reset`

_Source: `src/reinvention_ai_enterprise_memory/app.py:2489` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::reset_cache_metrics`_

**Reset cache metrics**

If tenant_id header is provided, resets only that tenant's metrics.
    Otherwise, resets all global metrics.
    
    Useful for testing or starting fresh measurement periods.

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

See also: [Sequence flow](../../flows/post__metrics_cache_reset.md) — call-graph walk from this handler with participant attribution.
