# `POST` `/v1/projects/init`

_Source: `src/reinvention_ai_enterprise_memory/app.py:2293` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::initialize_project`_

**Initialize a new project with a dedicated Milvus vector collection.**

This endpoint provisions an isolated enterprise memory space for a project and enforces
    referential integrity. The (tenant-id, classification-context) pair must exist
    in em_tenant_configs before a project can be created.

    Processing flow:
    1. Validates that (tenant-id, classification-context) exists in em_tenant_configs
    2. Checks for duplicate projects (same name + tenant + context + language)
    3. Generates a unique project_id and Milvus collection name
    4. Creates a dedicated Milvus collection for the project
    5. Persists project metadata to PostgreSQL
    6. If the DB insert fails after Milvus creation, the orphaned collection is automatically rolled back (dropped)

    Classification context and language are taken from headers.

    Error responses:
    - 400: Missing required fields or invalid input
    - 404: Tenant configuration not found. Register the tenant in em_tenant_configs first.
    - 409: Duplicate project with identical name, tenant, context, and language already exists.
    - 422: (tenant_id, classification_context) violates the foreign key constraint on the em_projects table.
    - 500: Milvus collection creation failed or unexpected database error.

**Tags:** `v1`

## Parameters

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `tenant_id` | `header` | `str` | yes | `Header(...` | — |
| `classification_context` | `header` | `str` | yes | `Header(
        ...` | — |
| `language` | `header` | `str` | yes | `Header(...` | — |
| `trace_id` | `header` | `str | None` | no | `None` | — |
| `x_product_caller` | `header` | `str | None` | no | `None` | — |
| `x_transaction_id` | `header` | `str | None` | no | `None` | — |

## Request body

Type: [`ProjectInitRequest`](../../data-model/projectinitrequest.md)

| Field | Type | Required |
|---|---|---|
| `project_id` | `Optional[str]` | no |
| `project_name` | `str` | no |
| `description` | `Optional[str]` | no |
| `embedding_dimension` | `int` | no |

## Responses

| Status | Type | Description |
|---|---|---|
| `201` | [`ProjectInitResponse`](../../data-model/projectinitresponse.md) | Successful response |
| `409` | — | Conflict |
| `422` | — | Validation error |
| `500` | — | Internal server error |

## Raised exceptions
- `HTTPException(409)`
- `HTTPException(422)`
- `HTTPException(500)`

---

See also: [Sequence flow](../../flows/post__v1_projects_init.md) — call-graph walk from this handler with participant attribution.
