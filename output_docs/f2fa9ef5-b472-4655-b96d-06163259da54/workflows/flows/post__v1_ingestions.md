# Sequence flow — `POST` `/v1/ingestions`

_Source: `src/reinvention_ai_enterprise_memory/app.py:291` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::create_ingestion`_

13 rendered call-graph hop(s) from `create_ingestion` (flow has 24 raw step(s) at depths up to 1; 11 filtered as decorators, builtins, helpers, or self-edges). Weakest step confidence 0.50.

**Participants:** Client → API → fn: create_ingestion → Module: reinvention_ai_enterprise_memory → Queue

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API
    participant fn_create_ingestion as fn: create_ingestion
    participant Module_reinvention_ai_enterprise_memory as Module: reinvention_ai_enterprise_memory
    participant Queue as Queue

    Client->>API: POST /v1/ingestions
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: file() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: identifier() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: files() (?)
    fn_create_ingestion->>Queue: Kafka() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: consumers() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: embeddings() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: response() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: scalability() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: tolerance() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: Documents() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: document_id() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: file() (?)
    fn_create_ingestion->>Module_reinvention_ai_enterprise_memory: ingest() (?)
    API-->>Client: response

    %% confidence per step: [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
```

## Step-by-step (raw call edges)

Every call edge the static-analysis pass identified for this handler, including ones the diagram suppressed as noise (HTTP-verb decorators, Python builtins, helpers like `Depends`/`Field`, common collection methods, and self-edges). The `Resolved` column tells you whether the callee was matched to a real chunk in this codebase.

| # | Depth | Caller | Callee | Participant | Resolved | Confidence | Source |
|---|---|---|---|---|---|---|---|
| 1 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `post` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:291` |
| 2 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:292` |
| 3 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `File` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:294` |
| 4 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `file` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:295` |
| 5 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:297` |
| 6 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Depends` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:298` |
| 7 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:299` |
| 8 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:303` |
| 9 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `ID` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:305` |
| 10 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:307` |
| 11 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:311` |
| 12 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `identifier` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:311` |
| 13 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Form` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:312` |
| 14 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `files` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:318` |
| 15 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Kafka` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:320` |
| 16 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `consumers` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:322` |
| 17 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `embeddings` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:325` |
| 18 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `response` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:330` |
| 19 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `scalability` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:332` |
| 20 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `tolerance` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:333` |
| 21 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `Documents` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:337` |
| 22 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `document_id` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:337` |
| 23 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `file` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:350` |
| 24 | 1 | `src/reinvention_ai_enterprise_memory/app.py::create_ingestion` | `ingest` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:350` |

---

See also: [API reference](../../api-reference/routes/post__v1_ingestions.md) — request / response schema, parameters, and OpenAPI fragment.
