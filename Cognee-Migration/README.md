# Cognee-Migration

SDK-coupled sidecar for the IH ↔ Cognee stack. Owns the operations
that **require** `import cognee` and therefore cannot live in the
HTTP-only Cognee-Service proxy.

Today it provides:

- `POST /api/v1/migrate` — relational DB (Postgres / SQLite) → cognee graph
- `GET /api/v1/datasets` — list datasets owned by the service account
- `GET /api/v1/graph/data` — raw `{nodes, edges}` JSON for a dataset
- `GET /test-graph.html` — single-file UI that drives the whole flow

---

## Where this fits

```
              ┌──────────────────────────────────────────────────┐
   Browser ──▶│ test-graph.html (served here, same-origin)        │
              └──────────────────────────────────────────────────┘
                    │ POST /api/v1/migrate
                    │ GET  /api/v1/datasets
                    │ GET  /api/v1/graph/data
                    ▼
              ┌──────────────────────────────────────────────────┐
   :8092  ──▶ │ Cognee-Migration   ←  ONLY module that imports   │
              │                       cognee. Runs in the cognee │
              │                       venv.                      │
              └──────────────────────────────────────────────────┘
                    │ (in-process SDK calls)
                    ▼
              ┌──────────────────────────────────────────────────┐
              │ Shared cognee data dirs (system/, data/, cache/) │
              └──────────────────────────────────────────────────┘
                    ▲
              ┌──────────────────────────────────────────────────┐
   :8091  ──▶ │ Upstream Cognee (`cognee --serve`)               │
              └──────────────────────────────────────────────────┘
                    ▲
                    │ HTTP only (no SDK imports)
              ┌──────────────────────────────────────────────────┐
   :8090  ──▶ │ Cognee-Service (HTTP proxy)                      │
              └──────────────────────────────────────────────────┘
                    ▲
                    │ HTTP
              ┌──────────────────────────────────────────────────┐
              │ IH + test-chat.html                              │
              └──────────────────────────────────────────────────┘
```

Cognee-Service stays unchanged. Anything Cognee-Migration creates
(datasets, graph data) becomes visible to IH and test-chat
**immediately**, because both services authenticate as the same
cognee service-account user.

---

## Quick start

You need the cognee venv (the one that runs `run_upstream_cognee.py`).
Cognee itself is already installed there.

```powershell
# 1) Activate the cognee venv
C:\Projects\Reinv.AI\cognee\.venv\Scripts\Activate.ps1

# 2) Install Cognee-Migration's small extra deps (one time)
cd C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-Migration
pip install -r requirements.txt

# 2a) Postgres support — required for postgres migrations. The cognee
#     venv does NOT install asyncpg by default. Skip this if you only
#     ever migrate SQLite sources.
pip install asyncpg

# 3) Make sure both Cognee-Service (8090) and upstream Cognee (8091)
#    are running first — see Cognee-Service/README.md.

# 4) Start the migration sidecar
python -m app.main
# → uvicorn on http://0.0.0.0:8092
```

Open <http://localhost:8092/test-graph.html> in a browser.

---

## Configuration

All env vars live in [`.env`](.env) (see [`.env.example`](.env.example)
for the documented template). Defaults are sensible for local dev.

| Variable                              | Default                                | Meaning                                                                                                                              |
| ------------------------------------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `COGNEE_MIGRATION_HOST`               | `0.0.0.0`                              | uvicorn bind                                                                                                                         |
| `COGNEE_MIGRATION_PORT`               | `8092`                                 | uvicorn port                                                                                                                         |
| `COGNEE_MIGRATION_LOG_LEVEL`          | `INFO`                                 | python logging level                                                                                                                 |
| `COGNEE_MIGRATION_SERVICE_EMAIL`      | `cognee_service@cognee.example.com`    | service-account user that owns migrated datasets — **must match** Cognee-Service's `COGNEE_UPSTREAM_AUTH_EMAIL`                       |
| `COGNEE_MIGRATION_SERVICE_PASSWORD`   | `change-me-in-prod`                    | pair with the above — **must match** Cognee-Service's `COGNEE_UPSTREAM_AUTH_PASSWORD`                                                |

---

## What it does (and what it doesn't)

### Migrate `POST /api/v1/migrate`

```json
{
  "dataset_name": "northwind_demo",
  "db_provider": "postgres",
  "db_host": "localhost",
  "db_port": 5432,
  "db_username": "postgres",
  "db_password": "postgres",
  "db_name": "northwind",
  "schema_only": false,
  "tables": ["customers", "orders"]
}
```

`tables` is **optional**. When omitted (or empty) every table in the
source DB is migrated — same as before this field existed. When set,
only those tables are passed through to `migrate_relational_database`;
any other table is dropped from the extracted schema before the SDK
sees it. The field accepts either a JSON array (as above) or a
comma-separated string for the test-page text input.

**Why this matters:** a full-data migration of a 41-table production
schema generates ~50 000 nodes (one per row, one per column-value).
That's well past what any in-browser force-directed layout can render
usefully — the canvas freezes or shows a useless blob. Restricting to
1–3 small tables keeps the resulting graph at ~50–500 nodes: a
**real, presentable picture** of rows, columns, and FK arrows with
no client-side filtering tricks. This is the recommended path for
demoing a row-level migration. For exploring an unfamiliar schema
without paying any embedding cost, use `schema_only: true` instead.

Behind the scenes, per
[the cognee docs](https://docs.cognee.ai/examples/relational-db-migration):

1. Service-account user resolved (created on first call).
2. `cognee_dataset` find-or-created via `create_authorized_dataset`.
3. `get_migration_config()` mutated with the request body — guarded
   by an `asyncio.Lock` because it's a process-wide singleton.
4. `set_database_global_context_variables(...)` scopes the call to
   the dataset's per-dataset graph/vector store.
5. `extract_schema()` → optional `tables` allow-list filter →
   `migrate_relational_database(...)`.
6. Response: dataset id, node/edge counts, table list.

If the caller passes a `tables` value that contains a name not in the
extracted schema, the request fails with `HTTP 400` and lists the
available table names. This is a fail-fast on typos rather than
silently migrating nothing.

**Synchronous** — the request hangs until cognee finishes. Fine
for the small test DBs the page targets; production should add a
job-id + polling endpoint.

### List `GET /api/v1/datasets`

Just the cognee datasets owned by the service account. Same scope
as Cognee-Service's `/api/v1/datasets` — they're mutually visible.

### Graph data `GET /api/v1/graph/data?dataset_name=…`

Returns `{nodes: [...], edges: [...]}` projected from cognee's
adapter-specific shape. **Not used by `test-graph.html` anymore**
— kept on the surface for tooling / scripted access where raw
JSON is preferred.

### Graph HTML `GET /api/v1/graph/html?dataset_name=…`

Returns the same interactive HTML graph cognee's
`/api/v1/visualize` produces — but rendered **in-process** rather
than by round-tripping through Cognee-Service → upstream cognee.

Why: cognee's Ladybug graph store is a single-writer-single-reader
embedded engine. As soon as Cognee-Migration finishes a migration
it's holding a live Ladybug connection to that dataset's `.lbug`
file. If you then ask `cognee --serve` (port 8091) to visualise
the same dataset, upstream tries to spawn its **own** Ladybug
subprocess for that file, blocks on the OS file lock, and dies
with `409 Subprocess init timed out after 60.0s (SIGTERM)`.
Rendering in this process avoids the cross-process file-lock
collision entirely.

`test-graph.html` iframes this endpoint directly.

### NOT here

- Search / RAG / chat — that's `Cognee-Service`.
- File ingest (`/add`, `/cognify`) — also `Cognee-Service`.
- Cross-service graph rendering for **non-migration** datasets
  (e.g. PDFs you ingested through `Cognee-Service /add` +
  `/cognify`): use `Cognee-Service /api/v1/graph?dataset_name=…`
  — that path is fine because Cognee-Service / upstream own the
  data exclusively, with no migration-side Ladybug handle to
  clash with.

---

## Important caveats

### Shared data dirs

Cognee-Migration writes directly to the cognee data dirs (`system/`,
`data/`, `cache/`) via the SDK — it does **NOT** go through the
upstream HTTP server. Implications:

- Upstream Cognee (8091) and Cognee-Migration run against the same
  on-disk DBs. With Kuzu / SQLite this works for the dev POC
  because writes are serialised through OS-level file locks, but
  long-running upstream operations can occasionally hit a busy lock
  during a migration. If you see "database is locked" errors, **stop
  upstream Cognee** for the duration of the migration and start it
  again after.
- With Postgres / Lance as the cognee backends this is a non-issue.

### Single-worker only

`app.main` uses `workers=1` on purpose. `get_migration_config()` is
an `@lru_cache` singleton — two worker processes each holding their
own cached config would diverge silently. Scale horizontally by
running multiple migration services on different ports, partitioned
by dataset.

### Service-account credentials

`COGNEE_MIGRATION_SERVICE_EMAIL` and `_PASSWORD` must match
Cognee-Service. If they drift, you'll see datasets in one but not
the other — cognee's ACL filters by `owner_id`.

---

## Troubleshooting

### `502 cognee.migrate failed: No module named 'cognee'`

You started the service from a venv that doesn't have the cognee SDK
installed — almost always the Cognee-Service venv. Cognee-Migration
**must** run inside the cognee venv (the same one `cognee --serve`
uses for port 8091).

Stop the current server, then:

```powershell
C:\Projects\Reinv.AI\cognee\.venv\Scripts\Activate.ps1

# Should print a path under cognee\.venv\Lib\site-packages\cognee\__init__.py
python -c "import cognee, sys; print(cognee.__file__); print(sys.executable)"

cd C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-Migration
pip install -r requirements.txt
python -m app.main
```

After the next call you'll see a much clearer error message — the
service now catches `ImportError` and prints the exact activation
command above instead of the bare "No module named 'cognee'".

### Browser requests go to `file:///C:/api/v1/migrate`

You opened `test-graph.html` by double-clicking the file. Open it via
the server URL instead:

```
http://localhost:8092/test-graph.html
```

Relative paths in the page (`fetch('/api/v1/migrate', ...)`) only
resolve to the migration service when the page itself is served by it.

### `litellm.UnsupportedParamsError: Setting dimensions is not supported for OpenAI text-embedding-3`

You'll see this during the `[OVERRIDE/PHASE] Indexing data-point
embeddings …` phase, followed by litellm retries with exponential
backoff. The root cause: cognee's `LiteLLMEmbeddingEngine` passes
`dimensions=<embed_dim>` to `litellm.aembedding`, but litellm's
OpenAI-compatibility validator rejects `dimensions` for any model
whose id doesn't start with `text-embedding-3-…`. Setting
`litellm.drop_params = True` does **NOT** fix it (cognee builds the
kwargs explicitly, so litellm treats `dimensions` as required).

**You don't need to do anything** — Cognee-Migration wraps
`litellm.aembedding` (and the sync `litellm.embedding` twin) at
startup to strip the kwarg before the call. The same patch lives in
`Cognee-Service/run_upstream_cognee.py` for the upstream 8091
process. Your startup log should include:

```
[PATCH/LITELLM] wrapped litellm.aembedding to strip the unsupported 'dimensions' kwarg before each call.
```

If that line is missing on a fresh restart, `apply_all()` didn't
run — see the bypass-failure entry above for diagnostics.

### `asyncpg.exceptions._base.InternalServerError` or `ModuleNotFoundError: No module named 'asyncpg'`

Postgres support is not installed in the cognee venv by default:

```powershell
pip install asyncpg
```

SQLite migrations don't need this.

### `ProgrammingError: relation "..." does not exist` on a Postgres source

If you see something like:

```
ProgrammingError: <class 'asyncpg.exceptions.UndefinedTableError'>:
relation "litellm_objectpermissiontable" does not exist
[SQL: SELECT * FROM LiteLLM_ObjectPermissionTable;]
```

…and you can clearly see the table exists in `psql`, this is the
**cognee unquoted-identifier bug**. Cognee's
`complete_database_ingestion` builds row-fetch SQL without `"…"`
around identifiers, so Postgres folds mixed-case names to lowercase
and fails to find them. Affects LiteLLM, Prisma, Hibernate, and
Django models with custom `Meta.db_table`.

**You don't need to do anything** — `migration_runner.py` imports
`migrate_relational_database` from `app/_cognee_patches.py` (our
quoted-identifier reimplementation), **not** from cognee. Cognee's
broken function is never on the call path. Your startup log should
include:

```
[OVERRIDE] cognee migrate_relational_database bypass is active
```

And every migrate request logs node + edge counts via
`[OVERRIDE/MIGRATE]` when it finishes. If those lines are missing
on a migrate, something has re-imported cognee's broken version —
`migration_runner.py` has a sanity check that raises a clear
RuntimeError in that case.

> ### Why a bypass instead of a monkey-patch?
>
> We originally `setattr`-patched
> `cognee.tasks.ingestion.migrate_relational_database.complete_database_ingestion`
> at boot. The patch appeared to apply (log lines fired, the
> `__module__` assertion passed) but at request time cognee still
> ran its original function. Rather than spelunk through cognee's
> import graph to find the cause, we now own the call ourselves.
> See `app/_cognee_patches.py` for details.

---

## Files at a glance

```
Cognee-Migration/
├── app/
│   ├── __init__.py
│   ├── config.py                  # pydantic-settings, port 8092
│   ├── dependencies.py            # MIGRATION_LOCK + service-account user cache
│   ├── main.py                    # FastAPI app, CORS, router wiring
│   ├── models/
│   │   ├── requests.py            # MigrateRequest
│   │   └── responses.py           # MigrateResponse, DatasetDTO, GraphDataResponse
│   ├── routers/
│   │   ├── datasets.py            # GET /api/v1/datasets
│   │   ├── graph.py               # GET /api/v1/graph/data
│   │   ├── health.py              # GET /health
│   │   ├── migrate.py             # POST /api/v1/migrate
│   │   └── ui.py                  # GET / + GET /test-graph.html
│   └── services/
│       ├── migration_runner.py    # The SDK-coupled work for migrate
│       └── graph_introspect.py    # The SDK-coupled work for listing + graph data
├── test-graph.html                # Single-file UI, vis-network from CDN
├── requirements.txt               # fastapi, uvicorn, pydantic-settings
├── .env / .env.example
└── README.md
```
