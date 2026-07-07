# `GET` `/v1/ingestions/{ingestion_id}`

_Source: `src/reinvention_ai_enterprise_memory/app.py:783` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status`_

**Get the status of an ingestion request from dynamic table**

Args:
        ingestion_id: The ingestion ID to query
        headers: Validated tenant headers (tenant-id, classification-context, language)
        version: Specific version (optional, defaults to latest)

    Returns:
        IngestionResponse with current status (latest version or specific version)

**Tags:** `v1`

## Parameters

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `ingestion_id` | `path` | `str` | yes | — | — |
| `version` | `query` | `int | None` | no | `None` | — |

## Responses

| Status | Type | Description |
|---|---|---|
| `200` | [`IngestionResponse`](../../data-model/ingestionresponse.md) | Successful response |
| `404` | — | Not found |
| `500` | — | Internal server error |

## Raised exceptions
- `HTTPException(404)`
- `HTTPException(500)`

---

See also: [Sequence flow](../../flows/get__v1_ingestions_ingestion_id.md) — call-graph walk from this handler with participant attribution.
