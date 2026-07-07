# Sequence flow — `GET` `/v1/ingestions/{ingestion_id}`

_Source: `src/reinvention_ai_enterprise_memory/app.py:783` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status`_

11 rendered call-graph hop(s) from `get_ingestion_status` (flow has 24 raw step(s) at depths up to 2; 13 filtered as decorators, builtins, helpers, or self-edges). Weakest step confidence 0.50.

**Participants:** Client → API → fn: get_ingestion_status → Module: reinvention_ai_enterprise_memory → Service: Ingestion → Database

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API
    participant fn_get_ingestion_status as fn: get_ingestion_status
    participant Module_reinvention_ai_enterprise_memory as Module: reinvention_ai_enterprise_memory
    participant Service_Ingestion as Service: Ingestion
    participant Database as Database

    Client->>API: GET /v1/ingestions/{ingestion_id}
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: headers() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: version() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: status() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: uuid4() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: validate_ingestion_id() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: validate_version() (?)
    fn_get_ingestion_status->>Service_Ingestion: IngestionService()
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: status() (?)
    fn_get_ingestion_status->>Module_reinvention_ai_enterprise_memory: close() (?)
    Service_Ingestion->>Database: TenantConfigRepository()
    Service_Ingestion->>Database: IngestionRepository()
    API-->>Client: response

    %% confidence per step: [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 1.0, 0.5, 0.5, 0.85, 0.85]
```

## Step-by-step (raw call edges)

Every call edge the static-analysis pass identified for this handler, including ones the diagram suppressed as noise (HTTP-verb decorators, Python builtins, helpers like `Depends`/`Field`, common collection methods, and self-edges). The `Resolved` column tells you whether the callee was matched to a real chunk in this codebase.

| # | Depth | Caller | Callee | Participant | Resolved | Confidence | Source |
|---|---|---|---|---|---|---|---|
| 1 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:783` |
| 2 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:784` |
| 3 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:786` |
| 4 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:787` |
| 5 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `headers` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:795` |
| 6 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `version` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:796` |
| 7 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `status` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:799` |
| 8 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:806` |
| 9 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `uuid4` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:806` |
| 10 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:807` |
| 11 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:808` |
| 12 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `validate_ingestion_id` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:811` |
| 13 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `validate_version` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:813` |
| 14 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `info` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:817` |
| 15 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py::IngestionService` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:827` |
| 16 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `status` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:830` |
| 17 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:831` |
| 18 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `HTTPException` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:840` |
| 19 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `close` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:848` |
| 20 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `error` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:851` |
| 21 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `error` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:854` |
| 22 | 1 | `src/reinvention_ai_enterprise_memory/app.py::get_ingestion_status` | `HTTPException` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:855` |
| 23 | 2 | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py::IngestionService` | `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py::TenantConfigRepository` | `src` | yes | 0.85 | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:38` |
| 24 | 2 | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py::IngestionService` | `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py::IngestionRepository` | `src` | yes | 0.85 | `src/reinvention_ai_enterprise_memory/services/ingestion_service.py:39` |

---

See also: [API reference](../../api-reference/routes/get__v1_ingestions_ingestion_id.md) — request / response schema, parameters, and OpenAPI fragment.
