# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Route auth matrix

Every route in the system, ordered by protection state (open routes first — they're the audit priority), then by path. Each row links back to the per-route reference page.

| Auth | Method | Path | Mechanism | Source |
|---|---|---|---|---|
| 🔓 open | `GET` | [`/`](../reference/routes/get.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:179` |
| 🔓 open | `GET` | [`/metrics/cache`](../reference/routes/get__metrics_cache.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| 🔓 open | `POST` | [`/metrics/cache/reset`](../reference/routes/post__metrics_cache_reset.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2489` |
| 🔓 open | `POST` | [`/v1/ingestions`](../reference/routes/post__v1_ingestions.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:291` |
| 🔓 open | `GET` | [`/v1/ingestions/{ingestion_id}`](../reference/routes/get__v1_ingestions_ingestion_id.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:783` |
| 🔓 open | `POST` | [`/v1/projects/init`](../reference/routes/post__v1_projects_init.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| 🔓 open | `POST` | [`/v1/retrieval`](../reference/routes/post__v1_retrieval.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:858` |
