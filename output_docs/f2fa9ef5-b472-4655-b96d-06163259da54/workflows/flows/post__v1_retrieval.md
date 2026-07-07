# Sequence flow — `POST` `/v1/retrieval`

_Source: `src/reinvention_ai_enterprise_memory/app.py:858` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents`_

16 rendered call-graph hop(s) from `retrieve_documents` (flow has 24 raw step(s) at depths up to 1; 8 filtered as decorators, builtins, helpers, or self-edges). Weakest step confidence 0.50. Diagram truncated from 16 renderable steps.

**Participants:** Client → API → fn: retrieve_documents → Module: reinvention_ai_enterprise_memory

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API
    participant fn_retrieve_documents as fn: retrieve_documents
    participant Module_reinvention_ai_enterprise_memory as Module: reinvention_ai_enterprise_memory

    Client->>API: POST /v1/retrieval
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: hybrid() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: BM25() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: semantic() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: tenant_config() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: PostgreSQL() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: search_query() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: ingestion_id() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: document() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: chunk_limit() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: page() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: filter_criteria() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: identifier() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: context() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: code() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: perf_counter() (?)
    fn_retrieve_documents->>Module_reinvention_ai_enterprise_memory: uuid4() (?)
    API-->>Client: response

    %% confidence per step: [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    %% truncated to 16 rendered steps (flow has 24 raw)
```

## Step-by-step (raw call edges)

Every call edge the static-analysis pass identified for this handler, including ones the diagram suppressed as noise (HTTP-verb decorators, Python builtins, helpers like `Depends`/`Field`, common collection methods, and self-edges). The `Resolved` column tells you whether the callee was matched to a real chunk in this codebase.

| # | Depth | Caller | Callee | Participant | Resolved | Confidence | Source |
|---|---|---|---|---|---|---|---|
| 1 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `post` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:858` |
| 2 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:863` |
| 3 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:866` |
| 4 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:867` |
| 5 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `hybrid` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:873` |
| 6 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `BM25` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:873` |
| 7 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `semantic` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:873` |
| 8 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `tenant_config` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:876` |
| 9 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `PostgreSQL` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:880` |
| 10 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `search_query` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:884` |
| 11 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `ingestion_id` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:885` |
| 12 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `document` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:885` |
| 13 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `chunk_limit` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:886` |
| 14 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `page` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:886` |
| 15 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `filter_criteria` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:887` |
| 16 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `identifier` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:888` |
| 17 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `context` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:889` |
| 18 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `code` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:890` |
| 19 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `perf_counter` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:901` |
| 20 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:908` |
| 21 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `uuid4` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:908` |
| 22 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:909` |
| 23 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:910` |
| 24 | 1 | `src/reinvention_ai_enterprise_memory/app.py::retrieve_documents` | `validate_search_query` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:914` |

---

See also: [API reference](../../api-reference/routes/post__v1_retrieval.md) — request / response schema, parameters, and OpenAPI fragment.
