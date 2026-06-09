# Cognee Service

Thin **HTTP proxy** in front of an upstream [Cognee](https://www.cognee.ai/)
server. Modeled exactly on the LiteLLM-proxy pattern that IH already
uses: this wrapper owns the stable internal contract and the NFRs
(auth, throttling, request-id, access log); the upstream Cognee
process owns the SDK + databases.

---

## 1. The two-process topology (= LiteLLM pattern)

```mermaid
flowchart LR
    IH["IH<br/>(httpx client)"] -->|"HTTP /api/v1/*"| Proxy["Cognee-Service<br/>(this app, port 8090)<br/>NFRs + stable contract"]
    Proxy -->|"HTTP forward"| Upstream["cognee --serve<br/>(upstream, port 8091)<br/>SDK in-process"]
    Upstream --> Stores[("SQLite / LanceDB / KuzuDB<br/>(or Postgres / pgvector / Neo4j …)")]
```

Identical pattern on both stateful backends:

| Layer | LiteLLM stack | Cognee stack |
|---|---|---|
| IH client | `MCPConnector` / LiteLLM httpx client | `services/cognee_service.py` (httpx) |
| Proxy (NFRs + stable contract) | LiteLLM proxy | **this app** |
| 3rd-party engine | (none — proxy talks straight to providers) | `cognee --serve` (own process, own venv) |
| Storage | Postgres on the LiteLLM proxy | SQLite / LanceDB / KuzuDB owned by upstream Cognee |
| 3rd-party SDK inside our process? | **No** | **No** (this is the whole point) |

The Cognee SDK is **not** installed in this wrapper's venv. All ~50
transitive packages stay on the upstream Cognee process, isolating
this service from supply-chain risk in the same way the LiteLLM
migration isolated IH from raw LLM-SDK risk.

## 2. Why this design

| Concern | What the proxy boundary buys you |
|---|---|
| **Supply-chain isolation** | CVEs in cognee/lancedb/kuzu/sentence-transformers/… stay in upstream Cognee. Our wrapper's SBOM is fastapi + uvicorn + httpx + pydantic. |
| **Process & memory isolation** | Vector-store / graph crashes don't tank this wrapper. Upstream can OOM and restart independently. |
| **Version independence** | Upgrade upstream Cognee on its own cadence. Re-test only the few endpoint shapes we forward. |
| **Stable internal contract** | IH always talks to `/api/v1/{add,cognify,search}` on this proxy. Upstream may rename endpoints across versions — we absorb the diff via env overrides (`COGNEE_UPSTREAM_*_PATH`). |
| **Operational chokepoint** | Auth, throttling, request-id, audit log all live here. Upstream Cognee doesn't need to know about IH's auth model. |
| **Multi-tenant routing (future)** | Tomorrow we can route tenant A → upstream Cognee #1 and tenant B → upstream Cognee #2 by extending this proxy. Impossible inside the SDK. |

## 3. What runs where

```
┌────────────────────────────┐     ┌────────────────────────────┐
│ Cognee-Service (this app)  │     │ cognee --serve (upstream)  │
│ port 8090                  │     │ port 8091                  │
│ venv: fastapi+uvicorn+httpx│     │ venv: cognee+all SDK deps  │
│                            │     │                            │
│  /api/v1/add               │ ──► │  /api/v1/add               │
│  /api/v1/cognify           │ ──► │  /api/v1/cognify           │
│  /api/v1/search            │ ──► │  /api/v1/search            │
│  /health                   │     │                            │
│                            │     │  └─► SQLite / LanceDB /    │
│  middleware/               │     │      KuzuDB on disk        │
│    auth, throttle, logging │     │                            │
└────────────────────────────┘     └────────────────────────────┘
```

## 4. Endpoints (this proxy)

| Method | Path | Body | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | – | Proxy liveness. Does NOT probe upstream. |
| `POST` | `/api/v1/add?datasetName=...` | multipart `data` | Forwarded to upstream `/api/v1/add`. |
| `POST` | `/api/v1/cognify` | `{ "dataset_name": "..." }` | Forwarded to upstream `/api/v1/cognify`. |
| `POST` | `/api/v1/search` | `{ "dataset_name", "query", "query_type", "top_k" }` | Forwarded to upstream `/api/v1/search`. |

Swagger UI: <http://localhost:8090/docs>.

### 4.1 API data flow (layman view)

What each proxy endpoint actually does from the moment a caller
hits it to the moment a response is shipped back. The proxy is
intentionally thin — every business-grade operation ends with a
forward call to upstream cognee on 8091. (For the full end-to-end
sequence including the JWT handshake, see section 14.)

Every request below funnels through the same middleware stack
before it touches the router:

```
request_id → access_log → auth → throttle → router → cognee_client → upstream
```

The `x-request-id` stamp is the single string you grep for in both
the proxy log and the upstream cognee log when debugging "I called
X and it never returned" — same ID on both sides, you can see
exactly where it stalled.

#### `GET /health`

- **What you ask**: "Is the proxy up?"
- **What it does**: returns `{"status":"ok"}`. **Does NOT** probe
  upstream cognee — that's deliberate, because liveness should
  stay 200 even during a controlled upstream restart so the
  process supervisor doesn't reap the proxy.
- **Use when**: load-balancer health check; smoke test that this
  port is bound at all.

#### `GET /api/v1/datasets`

- **What you ask**: "Which datasets does upstream cognee know about?"
- **What it does**:
  1. Pulls the cached service-account JWT, or runs the cold-start
     `register → login` handshake if there isn't one (see section
     13).
  2. Forwards `GET /api/v1/datasets` to upstream with the JWT.
  3. Returns upstream's response verbatim: a list of `{id, name}`
     dicts.
  4. If upstream returns 401, the proxy drops the cached JWT,
     re-logs in once, and retries the call — invisibly.
- **Use when**: confirming the staging surface is clean before a
  search. Stops the classic "wrong document answered" failure
  where two unrelated uploads landed in one dataset.

#### `POST /api/v1/add?datasetName=…`

- **What you send**: a multipart body with one or more
  `data=<file>` parts. Files can be any cognee-supported type
  (PDF, MD, TXT, DOCX, …).
- **What it does**:
  1. Counts total upload bytes against `COGNEE_MAX_UPLOAD_MB`;
     rejects with 413 *before* forwarding so upstream never
     wastes work on a payload it would also reject.
  2. Re-packages each upload as a fresh multipart part for the
     forward (part name is always `data=…`, matching cognee's
     contract).
  3. Forwards `POST /api/v1/add?datasetName=…` with the JWT.
     Connection-pool reuse and transient-error retry
     (408 / 502 / 503 / 504 / `ConnectError` / `ReadTimeout`) are
     handled inside `cognee_client.py` with exponential backoff
     + jitter — invisible to the caller.
  4. Wraps upstream's response into the proxy's stable
     `AddResponse` shape: `{dataset, files_ingested, detail}`.
- **What it does NOT do**: no parsing, no embedding, no graph
  build. `add` just stages the raw files inside cognee's
  relational store for `cognify` to consume next.
- **Use when**: any time a new document needs to enter the
  knowledge base. Cognee de-duplicates on file content hash so
  re-uploading the same file is a no-op.

#### `POST /api/v1/cognify`

- **What you send**: `{"dataset_name": "<name>"}`.
- **What it does**:
  1. Forwards `POST /api/v1/cognify` to upstream with the JWT.
  2. Upstream cognee then runs its full ingestion pipeline on
     every file in the dataset:
     - Chunk each file into semantic segments.
     - Embed every chunk via the configured `EMBEDDING_MODEL`
       (in this stack: routed through LiteLLM → Bedrock Cohere).
     - Upsert vectors into LanceDB (or pgvector / Qdrant /
       whichever vector backend upstream was configured for).
     - Extract entities + relations with the configured LLM.
     - Write nodes + edges into KuzuDB (or Neo4j).
     - Mark the dataset as `cognified` in the relational store.
  3. Returns `CognifyResponse` once upstream finishes.
- **Idempotent**: re-running the same dataset name picks up newly
  added files without rebuilding the existing graph — that's how
  incremental uploads work.
- **Cost**: every cognify embeds + entity-extracts every chunk.
  Watch usage on the LiteLLM endpoint.
- **Use when**: right after `/add` for the first time, and after
  every incremental `/add` to fold new files into the graph.

#### `POST /api/v1/search`

- **What you send**: `{dataset_name, query, query_type, top_k}`.
  `query_type` controls upstream's retrieval strategy:
  - `GRAPH_COMPLETION` — vector top-k + graph neighbourhood
    expansion + LLM-composed answer (richest; also the
    expensive one).
  - `RAG_COMPLETION` — vector top-k + LLM-composed answer.
  - `SUMMARIES` — return `TextSummary` nodes only.
  - `CHUNKS` — return raw chunks only (no LLM composition).
  - `CODE` — code-aware retrieval.
- **What it does**:
  1. Forwards `POST /api/v1/search` to upstream with the JWT and
     `datasets=[dataset_name]`. Passing the dataset name is what
     makes upstream's ACL-scoped query only look inside the
     staged dataset — this is the mechanism that stops the
     cross-document contamination bug.
  2. Upstream runs the chosen retrieval mode, composes an answer
     where applicable, and returns its per-dataset
     `search_result` envelope.
  3. `_coerce_chunks` normalises that envelope into the chunk
     shape IH already understands — `[{text, score, metadata}]`.
     Without this normaliser, `GRAPH_COMPLETION` answers would
     silently surface as "0 chunks" even when cognee answered
     correctly.
  4. 401 → refresh JWT → retry once is transparent to the caller.
- **What you get back**: `SearchResponse{dataset, query, chunks}`.
- **Use when**: IH chat / canvas / test-chat answers user
  questions against staged documents.

#### `GET /api/v1/graph?dataset_name=…`

- **What you ask**: "Render the dataset's knowledge graph for me
  to look at."
- **What it does**:
  1. Resolves the human-readable dataset name to upstream's UUID
     via the dataset list.
  2. Calls upstream's `cognee_network_visualization` endpoint
     with that UUID and the JWT.
  3. Receives a self-contained HTML page (inline CSS + JS,
     D3 force-directed) and returns it verbatim as `text/html`.
- **Error contract**:
  - Unknown dataset name → `404 Not Found` (clearer than the
    generic 502 you'd otherwise see for transport failures).
  - Upstream auth / transport / render failure → `502 Bad
    Gateway` with the underlying reason in `detail`, so operators
    don't have to diff two server logs to find out why the
    iframe is blank.
- **Use when**: dropping a "View this dataset's graph" iframe
  into test-chat or canvas. The HTML is fully self-contained —
  no XHR fetch needed on the consumer side.

## 5. Service layout

```
Cognee-Service/
  app/
    main.py             # FastAPI app, CORS, middleware order, router mounting
    config.py           # pydantic-settings (COGNEE_* env prefix)
    dependencies.py     # CogneeClient (httpx forwarder) DI singleton
    middleware/
      auth.py           # Bearer-token auth (env-toggle, fail-closed on misconfig)
      throttle.py       # Token-bucket per IP (in-mem; Redis-swap-ready)
      logging.py        # x-request-id + access log
    routers/
      health.py         # GET /health
      datasets.py       # POST /api/v1/add, /api/v1/cognify
      search.py         # POST /api/v1/search
    services/
      cognee_client.py  # The forwarder — pure httpx, NO cognee import
    models/
      requests.py
      responses.py
  requirements.txt
  README.md             (this file)
  .env.example
  start-with-upstream.ps1   (Windows launcher — boots upstream + proxy in one shot)
```

**Invariant**: `app/services/cognee_client.py` does NOT import the
`cognee` package. Grep the repo to verify — only the upstream
Cognee process imports the SDK.

## 6. Storage backends (live on UPSTREAM, not here)

Storage is configured on the **upstream Cognee process**, not this
proxy. Cognee supports three storage slots:

| Slot | Default | Production-grade options |
| --- | --- | --- |
| Relational | SQLite (file) | Postgres |
| Vector | LanceDB (file) | pgvector, Qdrant, Weaviate, Milvus, Chroma, Pinecone |
| Graph | KuzuDB (file) | Neo4j, FalkorDB, NetworkX |

Set them in the upstream Cognee process's env, e.g.:

```env
# (upstream Cognee .env — NOT in this proxy's .env)
DB_PROVIDER=postgres
DB_URL=postgresql://user:pass@localhost:5432/cognee
VECTOR_DB_PROVIDER=pgvector
VECTOR_DB_URL=postgresql://user:pass@localhost:5432/cognee
```

This proxy doesn't know or care which engines upstream chose. The
HTTP contract is identical.

### Where Redis fits

**Redis is not a Cognee storage option.** Where Redis belongs in this
stack is one layer up — inside this proxy, as a cache or shared
throttle store:

- **Throttling**: `app/middleware/throttle.py` currently uses an
  in-process token bucket. Swap `_buckets` for a Redis client when you
  need multi-instance throttling.
- **Search-result cache**: a new middleware that hashes
  `(dataset, query, top_k)` and caches the chunk list in Redis.

Neither is wired today — both are deliberate extension points.

## 7. Non-functional middleware slots

Every middleware is **off by default**, toggled via env, and applied
in this order:

```
request_id  →  access_log  →  auth  →  throttle  →  router (forward to upstream)
```

| Concern | Default | Toggle | File |
| --- | --- | --- | --- |
| Bearer auth | off | `COGNEE_AUTH_ENABLED=true` + `COGNEE_AUTH_TOKEN=...` | `app/middleware/auth.py` |
| Throttling  | off | `COGNEE_THROTTLE_ENABLED=true` + `COGNEE_THROTTLE_RPS` / `COGNEE_THROTTLE_BURST` | `app/middleware/throttle.py` |
| Access log  | always on | – | `app/middleware/logging.py` |
| Request-id  | always on | – | `app/middleware/logging.py` |

Auth fails closed — `auth_enabled=true` with an empty token rejects
every request with 503.

---

## 8. Running locally on Windows (no Docker, no WSL)

You will start **two processes** — same as you do for LiteLLM today:

1. The upstream `cognee --serve` process on port **8091** (owns the DBs).
2. This proxy on port **8090** (owns the NFRs).

### 8a. Start the upstream Cognee server (one-time setup)

```powershell
# Fresh, ISOLATED venv for upstream — keeps cognee SDK deps out of
# the proxy's venv.
mkdir C:\cognee-upstream
cd C:\cognee-upstream
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install cognee

# Storage roots — Cognee 1.1 has THREE independent root dirs and ALL
# THREE must point at writable, ALREADY-CREATED folders or alembic
# startup migration crashes with "unable to open database file".
mkdir C:\cognee-data\data
mkdir C:\cognee-data\system
mkdir C:\cognee-data\cache
```

Copy the upstream env template into the upstream folder and rename to
`.env`. It mirrors the ITSM agent's LiteLLM shape (single tenant key,
LiteLLM proxy as the OpenAI-compatible endpoint), so you reuse exactly
the credentials you already have:

```powershell
cd C:\cognee-upstream
copy C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-Service\upstream.env.example .env
notepad .env
```

In `.env`, fill the same values you use for ITSM agent. The template
exposes exactly **4 user-editable lines** for the LiteLLM tenant — the
Cognee SDK plumbing below them just references those 4 via `${…}`
interpolation (expanded by the launcher on load):

```env
# ── Edit only these 4 lines ──────────────────────────────────────────
LITELLM_URL=http://localhost:4000                       # = ITSM's LLM_API_URL
LITELLM_API_KEY=<single tenant LiteLLM key>             # = ITSM's LLM_API_KEY
LLM_MODEL=bedrock-claude-sonnet-4-5                     # = ITSM's LLM_MODEL
EMBEDDING_MODEL=<your-litellm-embedding-model-id>

# ── SDK plumbing (do not edit) ───────────────────────────────────────
LLM_PROVIDER=openai
LLM_ENDPOINT=${LITELLM_URL}
LLM_API_KEY=${LITELLM_API_KEY}
EMBEDDING_PROVIDER=openai
EMBEDDING_ENDPOINT=${LITELLM_URL}
EMBEDDING_API_KEY=${LITELLM_API_KEY}

# ── Cognee 1.1 server bind + POC posture (already set in template) ──
ENV=local
HTTP_API_HOST=0.0.0.0
HTTP_API_PORT=8091

# Access control is ON in this POC — that's the only mode in which
# Cognee actually scopes vector + graph queries to the staged dataset
# (otherwise you get the "cross-document contamination" bug). Cognee
# 1.1 forces REQUIRE_AUTHENTICATION=true whenever access control is on,
# so leave that var unset and let cognee derive it. The proxy holds a
# single service-account identity and handles the JWT flow for you —
# see section 13 (Authentication) below.
ENABLE_BACKEND_ACCESS_CONTROL=true
CACHING=false

# ── Storage roots (all three MUST be set and MUST already exist) ────
DATA_ROOT_DIRECTORY=C:\cognee-data\data
SYSTEM_ROOT_DIRECTORY=C:\cognee-data\system
CACHE_ROOT_DIRECTORY=C:\cognee-data\cache
```

> **Why 8 envs and not 4?** Cognee 1.1 internally splits its config
> into `LLMConfig` and `EmbeddingConfig`; both blocks must be present
> at runtime. The `LITELLM_*` block above is our single source of
> truth — the `LLM_*` / `EMBEDDING_*` lines just point at it.

Then boot the server (Cognee 1.1 entrypoint — host/port are taken from
the env vars above, **not** CLI flags). Use the launcher in this repo
instead of `python -m cognee.api.client` directly — it applies one
small runtime patch (see "Why the launcher" below):

```powershell
.\.venv\Scripts\Activate.ps1
python C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-Service\run_upstream_cognee.py
```

> **Why the launcher?** The launcher applies seven small runtime
> patches that work around cognee bugs, a Python 3.14 / uvicorn 0.47
> incompatibility, and one LiteLLM/Bedrock embedding-call quirk.
> Nothing inside the cognee Python package is touched, so pip
> reinstalls / fresh deploys keep working. See **section 15 (Runtime
> patches)** below for the full table — what each patch does, whether
> it's cognee's fault, and what would need to change in cognee or
> uvicorn for that patch to be deletable.

> **Cognee 1.0 → 1.1 note.** The old `python -m cognee.api.server`
> path was removed in 1.1; the FastAPI app now lives at
> `cognee.api.client:app`. The V1 routes we proxy — `/api/v1/add`,
> `/api/v1/cognify`, `/api/v1/search` — still work, so this proxy's
> defaults don't change.
>
> Auth posture matters: with `ENABLE_BACKEND_ACCESS_CONTROL=true`
> cognee forces `REQUIRE_AUTHENTICATION=true` and every call must
> carry a JWT. The proxy handles this for you (section 13). If you
> see `{"detail":"Unauthorized"}` on a smoke test, you're hitting
> upstream directly without a token, not through the proxy.

Verify upstream is alive in another shell:

```powershell
Invoke-RestMethod http://localhost:8091/docs            # OpenAPI UI
```

If the upstream server uses different endpoint paths than the
defaults this proxy assumes (`/api/v1/{add,cognify,search}`), set the
matching `COGNEE_UPSTREAM_*_PATH` overrides in this proxy's `.env`.

### 8b. Start this proxy (port 8090)

In a **separate shell**:

```powershell
cd C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-Service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env                          # ensure COGNEE_UPSTREAM_URL=http://localhost:8091

# Single-worker dev launch:
uvicorn app.main:app --host 0.0.0.0 --port 8090

# Multi-worker (production-shape) launch — uses every CPU core. On
# Windows, ~4 workers per box is a sane starting point; on Linux,
# ``--workers $((2 * $(nproc) + 1))`` is the classic recipe.
uvicorn app.main:app --host 0.0.0.0 --port 8090 --workers 4

# Or just ``python -m app.main`` — uvicorn worker count is then read
# from ``COGNEE_SERVICE_WORKERS`` in this proxy's .env.
```

> **Workers + JWT.** Each worker is an independent process with its own
> JWT cache and HTTP connection pool. Upstream cognee accepts the same
> service-account JWT from all of them, so increasing workers is the
> simplest way to scale throughput on a multi-core box. The
> auto-register flow is idempotent — after the first worker registers
> the service account, the others see `400 ALREADY_EXISTS` and proceed
> straight to login. Throttle bucket state is **per-worker**, so when
> running N workers the effective rate limit is N × `COGNEE_THROTTLE_RPS`.
> For truly shared throttling at multi-worker scale, swap the in-process
> bucket store for Redis (extension point flagged in
> `app/middleware/throttle.py`).

> **HTTP connection pool.** As of this build the proxy uses a single
> long-lived `httpx.AsyncClient` per worker with a connection pool
> (sized via `COGNEE_UPSTREAM_MAX_CONNECTIONS` /
> `COGNEE_UPSTREAM_MAX_KEEPALIVE_CONNECTIONS`). This eliminates the
> per-call TCP + TLS handshake that the previous "fresh client per call"
> design paid on every `/add` / `/cognify` / `/search` and is the
> biggest production perf win on the hot path. The pool is released
> on graceful shutdown via FastAPI's `on_event("shutdown")` so SIGTERM
> closes sockets cleanly.

> **Transient-error retries.** The forwarder retries calls that fail
> with a transient infrastructure error — HTTP `408 / 502 / 503 / 504`
> or transport-level exceptions (`ConnectError`, `ReadTimeout`,
> `RemoteProtocolError`). Retries use exponential backoff with ±50%
> jitter, bounded by `COGNEE_UPSTREAM_RETRY_ATTEMPTS` (default 3) and
> `COGNEE_UPSTREAM_RETRY_MAX_BACKOFF_MS` (default 5 s).
>
> What's NOT retried: 2xx/3xx (done), 4xx other than 408 (caller's
> fault — retrying won't help), 429 (don't amplify load on a
> rate-limited upstream), 500 (could be a real bug), 401 (handled
> separately by the JWT-refresh path — credentials, not transport).
>
> With this in place, cognee restarts, kuzu lock contention, and brief
> network jitter become invisible slowdowns for IH callers instead of
> user-visible `502 Bad Gateway` failures. Watch the proxy log for
> `[RETRY] attempt N/M …` lines to see retries in action.

Smoke test through the proxy (which forwards to upstream):

```powershell
Invoke-RestMethod http://localhost:8090/health

$form = @{ data = Get-Item "C:\some\sample.pdf" }
Invoke-RestMethod -Uri "http://localhost:8090/api/v1/add?datasetName=demo" -Method POST -Form $form

Invoke-RestMethod -Uri "http://localhost:8090/api/v1/cognify" -Method POST `
  -ContentType "application/json" `
  -Body (@{ dataset_name = "demo" } | ConvertTo-Json)

Invoke-RestMethod -Uri "http://localhost:8090/api/v1/search" -Method POST `
  -ContentType "application/json" `
  -Body (@{ dataset_name = "demo"; query = "what is in this document"; top_k = 5 } | ConvertTo-Json)
```

### 8c. One-shot launcher

For convenience there's a `start-with-upstream.ps1` that boots both
processes in two new PowerShell windows so you don't have to manage
them by hand:

```powershell
cd Cognee-Service
.\start-with-upstream.ps1
```

It assumes you've already done the venv + pip-install for both
processes once. The script doesn't manage the LLM env vars — set those
in your shell profile (or a `.env` Cognee reads) so they're picked up
by the upstream process.

## 9. Wiring IH at this proxy

In Integration Hub's `.env`:

```env
COGNEE_BASE_URL=http://localhost:8090
COGNEE_API_KEY=                 # only needed when COGNEE_AUTH_ENABLED=true on this proxy
```

In `config/context_builder_config.json`, flip either or both blocks:

```json
"project_context": { "context_backend": "cognee", ... }
"chat_context":    { "context_backend": "cognee", ... }
```

Restart IH. To roll back: set the flag to `"em"` and restart — IH's
EM call site is byte-identical to its pre-Cognee behaviour, so the
flip back is a true no-op.

## 10. Where state lives — at a glance

| Concern | Owned by | Survives restart of |
| --- | --- | --- |
| Raw documents | upstream Cognee (`$DATA_ROOT_DIRECTORY`) | upstream Cognee |
| Cognee system DB + LanceDB + KuzuDB | upstream Cognee (`$SYSTEM_ROOT_DIRECTORY`) | upstream Cognee |
| Cognify cache / intermediates | upstream Cognee (`$CACHE_ROOT_DIRECTORY`) | upstream Cognee |
| Document metadata | SQLite / Postgres (upstream) | upstream Cognee |
| Chunk vectors | LanceDB / pgvector / Qdrant (upstream) | upstream Cognee |
| Knowledge graph | KuzuDB / Neo4j (upstream) | upstream Cognee |
| LLM credentials | env on upstream Cognee process | – |
| Stable HTTP contract | **this proxy** (config.py) | this proxy |
| Auth / throttle policy | **this proxy** | this proxy |
| IH-side httpx client | IH process (in-memory) | IH |

Three concerns, three processes, three failure domains. Nothing
overlaps.

## 11. Operational checks

- **Proxy liveness**: `GET http://localhost:8090/health` — 200.
- **Upstream liveness**: `GET http://localhost:8091/docs` — Swagger UI.
- **Forwarder logs**: every forward emits `[FORWARD/add|cognify|search]` lines on the proxy.
- **Storage growth**: on upstream — `Measure-Object` against `$DATA_ROOT_DIRECTORY`.
- **LLM cost**: every `cognify` embeds + extracts every chunk. Watch usage on your LLM endpoint.

## 12. What is NOT in scope (yet)

Deliberate omissions flagged in code:

- Multi-tenant scoping at the proxy — single-tenant for the POC.
- Persistent Redis cache — extension point in `throttle.py` and a future `services/cache.py`.
- OBO / Keycloak token exchange (`auth.py` is static bearer).
- Distributed proxy deployment — in-memory token bucket only.
- The temporary upload helper at `IH/routers/cognee.py` — delete once canvas owns uploads.

---

## 13. Authentication (upstream Cognee + this proxy)

This stack has **two** auth boundaries. Knowing which is which saves
hours of debugging the next time something returns `401` or `400`.

### 13.1 Two boundaries, two tokens

```
client ─[token A]─▶ this proxy ─[token B = JWT]─▶ cognee --serve
```

| Token | Direction | Who issues / consumes | Purpose |
|---|---|---|---|
| **Proxy ingress token** (A) | client → proxy | Static bearer minted by you and pasted into proxy env | Authenticates IH / canvas / test-chat *into* the proxy. Off in dev (`COGNEE_AUTH_ENABLED=false`), on in production. |
| **Upstream JWT** (B) | proxy → cognee | `fastapi-users` on upstream cognee | Authenticates the proxy's service account *into* cognee so per-dataset ACL works. Proxy acquires + refreshes automatically. |

IH never sees the JWT. The proxy never reveals it to clients.

### 13.2 Why upstream auth is mandatory in this POC

Cognee 1.1 has a hard invariant: `ENABLE_BACKEND_ACCESS_CONTROL=true`
**forces** `REQUIRE_AUTHENTICATION=true`. You cannot have per-user /
per-dataset query scoping without authentication. Without ACL, every
search reads every collection — that's the "cross-document
contamination" bug we hit before flipping ACL on.

So upstream runs with `ENABLE_BACKEND_ACCESS_CONTROL=true` (and accepts
that auth is implicitly on), and this proxy holds a single
service-account identity to talk to it.

### 13.3 What the proxy does for you

`app/services/cognee_client.py` owns the JWT lifecycle:

1. **Cold start, lazy** — first upstream call triggers
   `POST /api/v1/auth/login` with the configured email + password.
2. **Auto-register on fresh DB** — if login returns `400`
   (`LOGIN_BAD_CREDENTIALS`, i.e. user doesn't exist yet) the proxy
   calls `POST /api/v1/auth/register` and re-logs in. Idempotent — on
   subsequent boots the register returns `400 ALREADY_EXISTS` and the
   proxy silently proceeds to login.
3. **Cached + reused** — the JWT is held in process memory and stacked
   into `Authorization: Bearer …` on every upstream call (a fresh
   `httpx.AsyncClient` per call, so connection lifecycles stay
   simple).
4. **401 → refresh → retry once** — any upstream `401` drops the
   cached token and runs the call again exactly once. No background
   refresh job, no clock skew.

A double-checked lock around the token cache prevents thundering-herd
logins on cold start (multiple concurrent first requests resolve
through a single login).

### 13.4 Configuration

In **this proxy's `.env`** (or env vars in production):

```env
COGNEE_UPSTREAM_AUTH_EMAIL=cognee_service@cognee.example.com
COGNEE_UPSTREAM_AUTH_PASSWORD=<change me — generated random string>
COGNEE_UPSTREAM_AUTH_LOGIN_PATH=/api/v1/auth/login
COGNEE_UPSTREAM_AUTH_REGISTER_PATH=/api/v1/auth/register
```

**Constraints on the email** (fastapi-users → pydantic `EmailStr` →
email-validator):

- Must contain a dot.
- **Must NOT end in** `.local`, `.localhost`, `.invalid`, `.test`,
  `.onion`, `.arpa`. These reserved TLDs are rejected with HTTP 400
  `REGISTER_INVALID_EMAIL` even though they look syntactically fine.
  Use a real domain you own, or `*.example.com` for dev (RFC 2606
  documentation domain, accepted by email-validator).

In **upstream `cognee/.env`** (production):

```env
ENABLE_BACKEND_ACCESS_CONTROL=true
# REQUIRE_AUTHENTICATION is forced true automatically — leave unset
JWT_SECRET=<random 32-byte secret — DO NOT keep the default>
JWT_LIFETIME_SECONDS=3600
```

### 13.5 Production hardening checklist

- Move email + password into your secret manager; rotate password
  ≥ every 90 days.
- Use a real domain you own (not `example.com`) and one distinct
  email per environment so cognee audit logs cleanly attribute
  writes.
- Pre-provision the service account once via an admin task, then
  remove / lock down `/api/v1/auth/register` so it isn't a public
  registration endpoint.
- Set `COGNEE_AUTH_ENABLED=true` + `COGNEE_AUTH_TOKEN=<random>` on
  this proxy so the **ingress** into the proxy is also authenticated.
- Set `JWT_SECRET` on upstream cognee to a generated 32-byte value
  (the default is insecure).
- When multi-tenant is needed: one upstream cognee user **per IH
  tenant**, keyed off an `X-Tenant-ID` header on the proxy. The
  current single-service-account model is single-tenant.

---

## 14. End-to-end sequence diagrams

Two flows for two deployments. The first is vanilla cognee out of the
box; the second is what this POC ships.

### 14.1 Flow A — Direct cognee (vanilla SDK, no proxy)

Use this when you own the cognee process directly, don't need NFR
boundaries, and can accept the cognee SDK inside your app's process.

```mermaid
sequenceDiagram
    autonumber
    participant App as App / SDK client
    participant CG as cognee --serve (8091)
    participant Rel as Relational DB
    participant Vec as Vector store
    participant Graph as Graph DB
    participant LLM as LiteLLM / OpenAI

    Note over App,CG: Auth handshake (first run)
    App->>CG: POST /api/v1/auth/register (if first run)
    App->>CG: POST /api/v1/auth/login
    CG-->>App: { access_token: JWT }

    Note over App,CG: Ingestion
    App->>CG: POST /api/v1/add (multipart files, Bearer JWT)
    CG->>Rel: insert Dataset + Data rows
    CG-->>App: 201 Created

    App->>CG: POST /api/v1/cognify (Bearer JWT)
    CG->>LLM: chunk + embed each segment
    CG->>Vec: upsert vectors
    CG->>LLM: extract entities + relations
    CG->>Graph: write nodes + edges
    CG->>Rel: mark dataset cognified
    CG-->>App: 200 OK

    Note over App,CG: Search (GRAPH_COMPLETION)
    App->>CG: POST /api/v1/search { datasets:[name], query, GRAPH_COMPLETION }
    CG->>Rel: resolve dataset name -> id (owner_id + tenant_id match)
    CG->>Vec: top-k similarity (ACL-scoped)
    CG->>Graph: neighborhood expand
    CG->>LLM: compose answer from retrieved context
    CG-->>App: [{ dataset_name, search_result: ["..."] }]
```

### 14.2 Flow B — Cognee via Cognee-Service proxy (this POC)

The two-process topology. IH stays SDK-free, the proxy owns the
service account, and the proxy normalises cognee's per-dataset
envelope into the chunk shape IH already understands.

```mermaid
sequenceDiagram
    autonumber
    participant Client as test-chat / canvas
    participant IH as IH (httpx)
    participant Px as Cognee-Service proxy (8090)
    participant CG as cognee --serve (8091)
    participant Stores as Relational + Vector + Graph
    participant LLM as LiteLLM / OpenAI

    Note over Px,CG: Cold start — proxy acquires JWT once, lazily

    Px->>CG: POST /api/v1/auth/login (service account email + password)
    alt user does not exist yet (fresh DB)
        CG-->>Px: 400 LOGIN_BAD_CREDENTIALS
        Px->>CG: POST /api/v1/auth/register
        CG-->>Px: 201 Created
        Px->>CG: POST /api/v1/auth/login
    end
    CG-->>Px: { access_token: JWT }  (cached in process memory)

    Note over Client,Px: Application traffic — ingestion

    Client->>IH: send chat message with attached file
    IH->>Px: POST /api/v1/add?datasetName=foo  (multipart)
    Px->>CG: POST /api/v1/add  (Bearer JWT)
    CG->>Stores: persist dataset + raw file refs
    CG-->>Px: 201 Created
    Px-->>IH: 201 Created

    IH->>Px: POST /api/v1/cognify { dataset_name: foo }
    Px->>CG: POST /api/v1/cognify  (Bearer JWT)
    CG->>LLM: chunk + embed
    CG->>Stores: write vectors + graph
    CG-->>Px: 200 OK
    Px-->>IH: 200 OK

    Note over Client,Px: Application traffic — search

    Client->>IH: user question + staged dataset
    IH->>IH: parse_project_context (latest message wins)
    IH->>Px: POST /api/v1/search { dataset_name, query, GRAPH_COMPLETION }
    Px->>CG: POST /api/v1/search  (Bearer JWT, datasets=[name])

    alt JWT expired / invalidated
        CG-->>Px: 401 Unauthorized
        Px->>CG: POST /api/v1/auth/login  (refresh)
        CG-->>Px: { access_token: JWT' }
        Px->>CG: POST /api/v1/search  (Bearer JWT')
    end

    CG->>Stores: ACL-scoped retrieval — 1 collection (dataset)
    CG->>LLM: compose answer from retrieved context
    CG-->>Px: [{ dataset_name, search_result: ["..."] }]
    Px->>Px: _coerce_chunks → flatten envelope to ChunkDTO list
    Px-->>IH: { dataset, query, chunks:[{ text, score, metadata }] }
    IH->>Client: assistant reply (with cognee answer composed in)
```

Differences vs Flow A:

- The proxy owns the JWT; IH stays SDK-free.
- The proxy's `_coerce_chunks` normalises cognee's per-dataset
  `search_result` envelope into the chunk shape IH already understands
  — without this, GRAPH_COMPLETION answers would silently surface as
  "0 chunks" even when cognee answered correctly.
- A 401 → refresh → retry path is transparent to the IH client.
- All NFRs (auth into the proxy, throttling, request-id, access log)
  live on the proxy, never on cognee or IH.

---

## 15. Runtime patches (`run_upstream_cognee.py`) — layman summary

`run_upstream_cognee.py` is a small launcher script that runs *before*
the upstream cognee server starts. It applies seven runtime patches.
Nothing inside the cognee Python package is touched, so pip reinstalls
and fresh deployments pick up the same fixes. Each patch maps to a
specific cognee defect, a Python/uvicorn incompatibility, or a
convenience.

| # | Patch | What it actually does (layman) | Is it cognee's fault? | Removable when… |
|---|---|---|---|---|
| 1 | `_force_unbuffered_stdout` | Turns off Python's print buffering so log lines appear immediately, not in bursts. | No — env convenience. | Launch with `python -u` instead. |
| 2 | `_load_upstream_env` | Reads `cognee/.env` with `python-dotenv` **before** any cognee module is imported. | Yes — cognee's own `.env` loader runs too late, so storage paths and `ENABLE_BACKEND_ACCESS_CONTROL` are missed on first import. | Cognee imports `dotenv` in its `cognee/__init__.py`. |
| 3 | `_ensure_storage_directories` | Creates `data/`, `system/`, `cache/`, and `system/databases/` if missing. | Yes — SQLite refuses to open a DB in a directory that doesn't exist; cognee assumes the dirs are there. Symptom: `sqlite3.OperationalError: unable to open database file` on a fresh install. | Cognee adds `os.makedirs(..., exist_ok=True)` before alembic. |
| 4 | `_apply_lifespan_tracing_patch` | Wraps cognee's startup steps with `print` statements so you can see exactly which step (migrations, vector migrations, default user) is running. | No — diagnostic only. | Delete whenever you no longer want the visibility. |
| 5 | `_apply_alembic_acl_migration_patch` (two layers) | **(a)** Replaces cognee's subprocess-based alembic runner with an in-process one (so other patches actually reach it) **and** pre-creates ORM-defined tables before migrations run. **(b)** Wraps the problematic `ab7e313804ae_permission_system_rework` migration so it no-ops if the `acls` table doesn't exist yet (fresh DB). | Yes — two real bugs: alembic runs in a subprocess, and that one migration assumes the table is already there. | Cognee runs alembic in-process **and** the migration guards itself with `if "acls" not in inspector.get_table_names(): return`. |
| 6 | `_apply_litellm_dimensions_patch` | Strips the `dimensions=` keyword from cognee's embedding call before it reaches LiteLLM. AWS Bedrock + Cohere `embed-multilingual-v3` rejects it with `ValidationException`. | Yes — cognee doesn't ask LiteLLM what the model supports before passing `dimensions`. | Cognee detects the provider and drops `dimensions` for Bedrock/Cohere, or you switch to an OpenAI `text-embedding-3-*` model that accepts it. |
| 7 | `_apply_uvicorn_lifespan_bypass_patch` | Manually runs the FastAPI lifespan startup (DB migrations + default user) and then starts uvicorn with `lifespan="off"`. | No — this is a uvicorn 0.47 + Python 3.14 bug: the ASGI lifespan "startup complete" callback never fires, so uvicorn never binds the port. | Bump uvicorn to 0.48+ (fix has landed in uvicorn `main`), or pin Python 3.12 (this project requires 3.14 for security reasons, so option 1 is the path). |

### 15.1 Net summary

- **4 of 7 patches** work around real cognee bugs / design choices:
  late env load, missing dir creation, subprocess-based alembic +
  non-defensive ACL migration, and a non-provider-aware embedding call.
- **2 of 7** are pure convenience / diagnostic — keep or delete with
  zero behavioural impact.
- **1 of 7** is a uvicorn/Python 3.14 compatibility gap that will close
  on the next uvicorn release.

Each patch can be removed in isolation as the upstream gap closes —
the launcher is the only file that has to change. Nothing about the
proxy itself or the cognee package is affected.

### 15.2 Deployment portability

Because every patch is a runtime monkey-patch in a launcher script
sitting *outside* the cognee package, redeploying to another server
or upgrading cognee with `pip install --upgrade cognee` does **not**
silently undo any of them. You ship one extra file alongside the
upstream cognee install (or bake it into the cognee container's
ENTRYPOINT) and the same posture moves with you.

---

For end-to-end flow including IH-side wiring, see the Cognee Context
Backend POC plan at `.cursor/plans/plan_d7ef7ce5.plan.md`.
