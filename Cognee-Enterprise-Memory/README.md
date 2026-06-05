# Cognee Enterprise Memory

A lightweight, self-contained service that lets users **create collections** (datasets with rich metadata), **upload documents**, **build a knowledge graph**, and **visualise it** — talking **directly** to upstream Cognee over HTTP. No SDK calls, no intermediate proxy hop.

```
┌──────────────────────────────────────────────┐
│  UI  (static index.html)                       │
│  tabs: Collections │ Knowledge Graph │ Traces  │
└───────────────────────┬────────────────────────┘
                        │  HTTP (JSON / multipart)
┌───────────────────────▼────────────────────────┐
│  FastAPI server  (:8095)                         │
│  - Postgres metadata store (schema "em")         │
│  - pluggable memory backend (registry)           │
│  - rate limit + concurrency cap middleware       │
│  - in-memory request/response trace buffer       │
└───────────────────────┬────────────────────────┘
                        │  HTTP + JWT (auto-registered service account)
┌───────────────────────▼────────────────────────┐
│  Upstream Cognee (:8091)                         │
│  /add  /cognify  /improve  /datasets             │
│  /visualize  /auth/*                             │
└──────────────────────────────────────────────────┘
```

## Why this exists

`Cognee-Service` proxies upstream Cognee. For enterprise-memory use-cases we don't need that extra hop — we want our app to own the **collection metadata** (description, visibility, document types, metadata schema) **and** talk directly to upstream for the heavy lifting (ingestion, cognify, graph). The backend layer is **pluggable**: Cognee is the only adapter today, but the router/store/UI are vendor-agnostic so another graph-RAG backend can be dropped in with no changes outside `server/backends/`.

## Layout

```
Cognee-Enterprise-Memory/
├── README.md
├── requirements.txt
├── .env.example
├── start_server.py             # uvicorn entrypoint
├── server/
│   ├── __init__.py
│   ├── config.py               # env-driven settings (dataclass)
│   ├── main.py                 # FastAPI app, lifespan, middleware, static mount
│   ├── store.py                # Postgres registry of collection metadata (asyncpg)
│   ├── tracing.py              # in-memory request/response ring buffer
│   ├── rate_limit.py           # per-IP sliding window + global concurrency cap
│   ├── upstream.py             # back-compat shim → server/backends
│   ├── backends/
│   │   ├── __init__.py         # MemoryBackend ABC + registry + factory
│   │   └── cognee.py           # Cognee adapter (httpx, JWT, retries, graph extraction)
│   └── routers/
│       ├── __init__.py
│       ├── collections.py      # create/read/delete + upload + cognify + graph
│       └── traces.py           # read-only trace inspection
└── ui/
    └── index.html              # single-file three-tab UI (Collections / Graph / Traces)
```

## HTTP API

Collections are addressed by their **public id** (`EM-DS-NNNNNN`), returned as `id` on create/list. The human-readable `name` is still unique, but the routes key off the id.

| Method | Path | Purpose |
|---|---|---|
| `GET`    | `/health`                                              | liveness + upstream URL |
| `POST`   | `/api/v1/collections`                                  | **create collection** (metadata only) |
| `GET`    | `/api/v1/collections`                                  | **list collections** (joined with upstream status) |
| `GET`    | `/api/v1/datasets`                                      | list collections **enriched with live graph stats + trust/health** |
| `GET`    | `/api/v1/collections/{id}`                             | read one collection |
| `DELETE` | `/api/v1/collections/{id}`                             | delete local metadata (+ optionally purge upstream) |
| `POST`   | `/api/v1/collections/{id}/files`                       | upload one+ files (multipart, field `files`) → upstream `/add` |
| `POST`   | `/api/v1/collections/{id}/cognify`                     | **start** a knowledge-graph build (async, returns `202`) |
| `GET`    | `/api/v1/collections/{id}/cognify/status`              | poll cognify state machine |
| `GET`    | `/api/v1/collections/{id}/graph?max_nodes=N`           | **loadgraph** — JSON `{subgraph:{nodes,edges},…}` for the D3 viz |
| `GET`    | `/api/v1/collections/{id}/graph/html`                  | raw upstream visualize HTML (iframe fallback) |
| `GET`    | `/api/v1/_traces?limit=N`                              | recent request/response traces (newest first) |
| `DELETE` | `/api/v1/_traces`                                      | clear the trace buffer |

### Create-collection payload

```json
{
  "name": "retail_banking_kyc",
  "description": "KYC compliance rules, onboarding…",
  "visibility": "private",
  "document_types": ["mixed"],
  "metadata_fields": [
    { "key": "title", "required": true, "source": "system" },
    { "key": "policy_id", "required": false, "source": "tenant" }
  ]
}
```

`name` must be 1–80 chars of letters, digits, hyphen, or underscore. `visibility` is `private` | `public`; `metadata_fields[].source` is `system` | `tenant`.

### Delete query params

| Param | Default | Effect |
|---|---|---|
| `purge_upstream` | `true`  | also delete the upstream dataset (files, chunks, graph) |
| `wait_upstream`  | `false` | block until upstream delete finishes; otherwise it runs in the background |

### Cognify is asynchronous

`POST …/cognify` returns `202` immediately and runs the build in a background task. Poll `GET …/cognify/status` until `status` is `succeeded` or `failed`. Once `succeeded`, the status response also carries a `stats` block derived from the freshly-built graph (it's `null` while `running` or on `failed`):

```json
{ "id": "EM-DS-123456", "collection": "retail_banking_kyc",
  "status": "succeeded", "started_at": "…", "finished_at": "…", "error": null,
  "stats": { "documents": 3, "chunks": 42, "entities": 118, "edges": 205, "nodes": 163 } }
```

A second cognify while one is already `running` returns `409`. If `EM_RUN_IMPROVE_AFTER_COGNIFY=true` (default), an upstream `/improve` refinement pass runs after a successful cognify (non-fatal if it fails).

### Datasets view — stats, trust & health

`GET /api/v1/datasets` returns the same collections as `/collections` but **enriched** for the dashboard. For each cognified collection it derives, concurrently (bounded to 5 at a time), a `stats` block from the live upstream graph plus two heuristic signals:

- **`stats`** — `{documents, chunks, entities, edges, nodes}`. Documents are distinct `file_path`s across chunk/document node types; everything else counts as an entity. Failures degrade silently to zeros (stats are advisory, not authoritative).
- **`trust`** — a `0–100` score from cognify state + graph density (`entities / documents`). `0` unless cognify `succeeded` with at least one document.
- **`health`** — `active` (succeeded, has entities) · `review` (succeeded, no entities) · `pending` (not yet built) · `failed`.

These are heuristics meant for the UI; replace them with a real signal when one is available.

### Loadgraph response

Matches the shape the D3 UI consumes (and the existing `Cognee-CodeGraph` shape):

```json
{
  "subgraph": {
    "nodes": [{"id": "...", "label": "...", "type": "...", "file_path": "...", "description": "...", "role": "default"}],
    "edges": [{"source": "...", "target": "...", "type": "..."}]
  },
  "total_nodes_in_dataset": 123,
  "total_edges_in_dataset": 456
}
```

Internally `loadgraph` calls upstream `GET /api/v1/visualize?dataset_id=<uuid>` (an HTML page), extracts the embedded `nodes` / `links` JS arrays, normalises them, drops dangling edges, and returns the canonical JSON. `max_nodes` (1–5000, default 500) caps the result. Use `/graph/html` if extraction fails for a non-standard upstream build.

## How upstream auth works

We talk to upstream as a **service-account user**. On the first call, the Cognee adapter:

1. tries `POST /api/v1/auth/login` (form-encoded)
2. on failure, registers via `POST /api/v1/auth/register`, then logs in again
3. caches the JWT for the process lifetime, refreshing once on a `401`

Configure credentials via `COGNEE_UPSTREAM_AUTH_EMAIL` / `COGNEE_UPSTREAM_AUTH_PASSWORD` (`.env`). The email must contain a dot and cannot end in `.local`/`.localhost`/`.test`/`.invalid`. A legacy static `COGNEE_UPSTREAM_TOKEN` can be supplied instead, in which case the JWT dance is skipped.

Transient upstream failures (`408/502/503/504` or transport errors) are retried with exponential backoff + jitter (`COGNEE_UPSTREAM_RETRY_*`).

## Storage

Collection metadata lives in **Postgres**, in a dedicated schema (default `em`) inside the **same database as upstream Cognee** (`cognee_db`) — same DB family, same ops/backup story, no collision with Cognee's tables or migrations. The schema (`em.em_collections`) is created/repaired on startup by `init_store()`.

- The Postgres registry is the source of truth for **collection metadata** (id, name, description, visibility, doc types, metadata schema, cognify state).
- Upstream Cognee tracks the **dataset payload** (files, chunks, graph) and is materialised lazily on the first `/files` upload.
- List/read responses **join** local metadata with the live upstream dataset list, surfacing `upstream_status` (`registered` once the dataset exists upstream, else `pending`).

## Operational hardening

- **Rate limiting** (`rate_limit.py`): per-IP sliding 60s window + a global in-flight concurrency cap. Breaches get a generic `429` with `Retry-After`. Health/UI/static/trace endpoints bypass it. Toggle with `EM_RATE_LIMIT_ENABLED`.
- **Tracing** (`tracing.py`): an in-memory ring buffer (last 200) records both incoming requests and outgoing upstream calls, with bodies truncated and multipart uploads summarised (not stored). Surfaced in the UI **Traces** tab and at `/api/v1/_traces`.

## Running

```powershell
# from this folder
pip install -r requirements.txt
Copy-Item .env.example .env       # then edit upstream URL/creds + DB DSN
python start_server.py
```

Requires a reachable Postgres (the `EM_DB_DSN` target) and a running upstream Cognee (`COGNEE_UPSTREAM_URL`). Open `http://localhost:8095/`:

- **Collections** — create a collection, upload files, kick off cognify.
- **Knowledge Graph** — pick a cognified collection and visualise it.
- **Traces** — inspect recent request/response pairs for debugging.

Interactive API docs are at `http://localhost:8095/docs`.

## Configuration

All settings are env-driven (loaded from `.env` if present) — see `.env.example` for the full list and `server/config.py` for defaults. Highlights:

| Variable | Default | Purpose |
|---|---|---|
| `EM_HOST` / `EM_PORT` | `0.0.0.0` / `8095` | bind address for this service |
| `EM_MEMORY_BACKEND` | `cognee` | which backend adapter to load |
| `EM_DB_DSN` | `postgresql://postgres:…@localhost:5432/cognee_db` | metadata Postgres |
| `EM_DB_SCHEMA` | `em` | dedicated schema for our tables |
| `COGNEE_UPSTREAM_URL` | `http://localhost:8091` | upstream Cognee base URL |
| `COGNEE_UPSTREAM_AUTH_EMAIL` / `_PASSWORD` | service-account creds | auto-registered on first use |
| `EM_RUN_IMPROVE_AFTER_COGNIFY` | `true` | run `/improve` after a successful cognify |
| `EM_RATE_LIMIT_ENABLED` | `true` | enable per-IP + concurrency limiting |
| `COGNEE_UPSTREAM_RETRY_ATTEMPTS` | `3` | retries for transient upstream errors |

## Adding another backend

The router only ever talks to a `MemoryBackend` (`server/backends/__init__.py`). To add one (e.g. LightRAG, GraphRAG, your own service):

1. Create `server/backends/mything.py` with a class subclassing `MemoryBackend` and implementing every abstract method (`list_datasets`, `delete_dataset`, `add_files`, `cognify`, `get_graph_json`; `improve` / `get_graph_html` are optional).
2. Register it in the `_REGISTRY` dict in `server/backends/__init__.py`.
3. Set `EM_MEMORY_BACKEND=mything` in `.env`.

No router, store, or UI changes required.

## Notes

- The graph viz is canvas-2D + D3 v7 force layout (Barnes-Hut θ=0.9) — comfortably handles a few hundred nodes at 60 fps. Sidebar filters: node type, edge type, min degree, hide isolated, labels-only.
- Multi-worker (`EM_UVICORN_WORKERS > 1`) is **not** safe today: the upstream JWT cache and the in-memory rate-limit/trace state are per-process. The Postgres store itself is multi-worker safe (asyncpg pool + UNIQUE constraints); share the JWT and limiter state (e.g. via Redis) before scaling out.
