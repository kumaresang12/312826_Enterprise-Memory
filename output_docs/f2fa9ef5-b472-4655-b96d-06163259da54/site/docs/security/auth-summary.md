# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Auth summary

Distribution of authentication mechanisms across the API surface. Detected from each handler's decorator / dependency / middleware (see `RouteAuth.evidence` in the static-analysis artifact for the concrete file:line that triggered the classification).

## Protection ratio

- **0** of 7 routes require auth.
- **7** are explicitly open (no auth detected).

## Unauthenticated routes

Routes that the scanner could not match against any auth decorator / dependency / middleware. Verify each one is intentionally public — health checks, OAuth callback URLs, and documentation endpoints belong here; user-data routes do not.

| Method | Path | Source |
|---|---|---|
| `GET` | [`/`](../api/get.md) | `src/reinvention_ai_enterprise_memory/app.py:179` |
| `GET` | [`/metrics/cache`](../api/get__metrics_cache.md) | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| `POST` | [`/metrics/cache/reset`](../api/post__metrics_cache_reset.md) | `src/reinvention_ai_enterprise_memory/app.py:2489` |
| `POST` | [`/v1/ingestions`](../api/post__v1_ingestions.md) | `src/reinvention_ai_enterprise_memory/app.py:291` |
| `GET` | [`/v1/ingestions/{ingestion_id}`](../api/get__v1_ingestions_ingestion_id.md) | `src/reinvention_ai_enterprise_memory/app.py:783` |
| `POST` | [`/v1/projects/init`](../api/post__v1_projects_init.md) | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| `POST` | [`/v1/retrieval`](../api/post__v1_retrieval.md) | `src/reinvention_ai_enterprise_memory/app.py:858` |
