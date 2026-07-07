# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Route auth matrix

Every route in the system, ordered by protection state (open routes first — they're the audit priority), then by path. Each row links back to the per-route reference page.

| Auth | Method | Path | Mechanism | Source |
|---|---|---|---|---|
| 🔓 open | `GET` | [`/`](../api/get.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:179` |
| 🔓 open | `GET` | [`/metrics/cache`](../api/get__metrics_cache.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| 🔓 open | `POST` | [`/metrics/cache/reset`](../api/post__metrics_cache_reset.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2489` |
| 🔓 open | `POST` | [`/v1/ingestions`](../api/post__v1_ingestions.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:291` |
| 🔓 open | `GET` | [`/v1/ingestions/{ingestion_id}`](../api/get__v1_ingestions_ingestion_id.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:783` |
| 🔓 open | `POST` | [`/v1/projects/init`](../api/post__v1_projects_init.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| 🔓 open | `POST` | [`/v1/retrieval`](../api/post__v1_retrieval.md) | `—` | `src/reinvention_ai_enterprise_memory/app.py:858` |
