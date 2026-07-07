# Sequence flow — `GET` `/`

_Source: `src/reinvention_ai_enterprise_memory/app.py:179` · Framework: `fastapi` · Handler: `src/reinvention_ai_enterprise_memory/app.py::root`_

1 rendered call-graph hop(s) from `root` (flow has 3 raw step(s) at depths up to 1; 2 filtered as decorators, builtins, helpers, or self-edges). Weakest step confidence 0.50.

**Participants:** Client → API → fn: root → Module: reinvention_ai_enterprise_memory

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API
    participant fn_root as fn: root
    participant Module_reinvention_ai_enterprise_memory as Module: reinvention_ai_enterprise_memory

    Client->>API: GET /
    fn_root->>Module_reinvention_ai_enterprise_memory: PostgreSQL() (?)
    API-->>Client: response

    %% confidence per step: [0.5]
```

## Step-by-step (raw call edges)

Every call edge the static-analysis pass identified for this handler, including ones the diagram suppressed as noise (HTTP-verb decorators, Python builtins, helpers like `Depends`/`Field`, common collection methods, and self-edges). The `Resolved` column tells you whether the callee was matched to a real chunk in this codebase.

| # | Depth | Caller | Callee | Participant | Resolved | Confidence | Source |
|---|---|---|---|---|---|---|---|
| 1 | 1 | `src/reinvention_ai_enterprise_memory/app.py::root` | `get` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:179` |
| 2 | 1 | `src/reinvention_ai_enterprise_memory/app.py::root` | `src/reinvention_ai_enterprise_memory/app.py::root` | `src` | yes | 1.00 | `src/reinvention_ai_enterprise_memory/app.py:180` |
| 3 | 1 | `src/reinvention_ai_enterprise_memory/app.py::root` | `PostgreSQL` | `src` | no | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:187` |

---

See also: [API reference](../../api-reference/routes/get.md) — request / response schema, parameters, and OpenAPI fragment.
