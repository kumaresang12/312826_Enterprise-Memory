# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — API Reference

<!-- alpha8-narrative:overview -->
## Overview

This page documents the seven HTTP endpoints that form the service's external API, built with FastAPI. The routes span core ingestion workflows, retrieval operations, project initialization, and observability features for cache metrics. All substantive endpoints live under the `/v1` prefix, establishing a versioned interface for integrators.

The ingestion lifecycle is central: `/v1/ingestions` accepts POST requests to start new ingestion jobs, while `/v1/ingestions/{ingestion_id}` supports GET requests to poll job status. Retrieval operations happen through `/v1/retrieval`, and project setup uses `/v1/projects/init`. Beyond the versioned API, the root path `/` likely serves health or metadata checks, and `/metrics/cache` with its companion `/metrics/cache/reset` provide runtime visibility into caching behavior.

The tables below enumerate each endpoint's HTTP method, path, and source location. Use this reference to understand request shapes, expected responses, and the operational boundaries of the API surface.
<!-- /alpha8-narrative:overview -->
7 endpoints across 3 tag(s). OpenAPI 3.1 spec at [`openapi.yaml`](openapi.yaml).

## metrics

| Method | Path | Summary | Auth | Source |
|---|---|---|---|---|
| `GET` | [`/metrics/cache`](routes/get__metrics_cache.md) | Cache metrics endpoint | — | `src/reinvention_ai_enterprise_memory/app.py:2419` |
| `POST` | [`/metrics/cache/reset`](routes/post__metrics_cache_reset.md) | Reset cache metrics | — | `src/reinvention_ai_enterprise_memory/app.py:2489` |

## untagged

| Method | Path | Summary | Auth | Source |
|---|---|---|---|---|
| `GET` | [`/`](routes/get.md) | Health check endpoint | — | `src/reinvention_ai_enterprise_memory/app.py:179` |

## v1

| Method | Path | Summary | Auth | Source |
|---|---|---|---|---|
| `POST` | [`/v1/ingestions`](routes/post__v1_ingestions.md) | Unified document ingestion endpoint with Kafka-based asynchronous processing | — | `src/reinvention_ai_enterprise_memory/app.py:291` |
| `GET` | [`/v1/ingestions/{ingestion_id}`](routes/get__v1_ingestions_ingestion_id.md) | Get the status of an ingestion request from dynamic table | — | `src/reinvention_ai_enterprise_memory/app.py:783` |
| `POST` | [`/v1/projects/init`](routes/post__v1_projects_init.md) | Initialize a new project with a dedicated Milvus vector collection. | — | `src/reinvention_ai_enterprise_memory/app.py:2293` |
| `POST` | [`/v1/retrieval`](routes/post__v1_retrieval.md) | Unified retrieve endpoint supporting multiple retrieval methods | — | `src/reinvention_ai_enterprise_memory/app.py:858` |
