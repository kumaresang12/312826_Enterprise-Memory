# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Workflows

<!-- alpha8-narrative:overview -->
## Overview

This page maps request flows through the enterprise memory service, tracking seven distinct routes from their HTTP entry points through internal processing steps. Each workflow represents a complete path from an incoming API call to its response, capturing the sequence of functions, service boundaries, and data transformations that execute along the way.

The most complex flows center on ingestion and retrieval operations. The `POST /v1/ingestions` route initiates document ingestion with 24 traced steps, while `POST /v1/retrieval` handles semantic search queries through a comparable execution depth. Project initialization via `POST /v1/projects/init` establishes the foundational context for subsequent operations. Observability endpoints like `GET /metrics/cache` and `POST /metrics/cache/reset` expose instrumentation hooks for monitoring cache behavior in production environments.

Use the tables below to examine step-by-step execution sequences for any route. Each flow entry links back to the source handler in `app.py` and enumerates the internal functions called during request processing, which helps identify bottlenecks or unexpected dependencies when debugging latency or error conditions.
<!-- /alpha8-narrative:overview -->
7 sequence diagram(s) rendered out of 7 route(s).

Each row links to a per-route page with a Mermaid `sequenceDiagram` block, participant attribution, and a step-by-step table with file:line citations.

## metrics

| Method | Path | Status | Hops | Weakest conf. | Source |
|---|---|---|---|---|---|
| `GET` | [/metrics/cache](flows/get__metrics_cache.md) | rendered | 11 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| `POST` | [/metrics/cache/reset](flows/post__metrics_cache_reset.md) | rendered | 11 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2489` |

## untagged

| Method | Path | Status | Hops | Weakest conf. | Source |
|---|---|---|---|---|---|
| `GET` | [/](flows/get.md) | rendered | 1 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:179` |

## v1

| Method | Path | Status | Hops | Weakest conf. | Source |
|---|---|---|---|---|---|
| `POST` | [/v1/ingestions](flows/post__v1_ingestions.md) | rendered | 13 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:291` |
| `GET` | [/v1/ingestions/{ingestion_id}](flows/get__v1_ingestions_ingestion_id.md) | rendered | 11 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:783` |
| `POST` | [/v1/projects/init](flows/post__v1_projects_init.md) | rendered | 13 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| `POST` | [/v1/retrieval](flows/post__v1_retrieval.md) | rendered | 16 | 0.50 | `src/reinvention_ai_enterprise_memory/app.py:858` |
