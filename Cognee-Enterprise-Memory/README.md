# Cognee-Enterprise-Memory

Enterprise Memory service on port 8095.

This module provides:
- Collection management
- Document upload and cognify orchestration
- Graph visualization
- Repo ingestion in two modes:
  - Ingest as Text (semantic path)
  - Build Structural Graph (codify path via /api/v1/code/datapoints on upstream)

## Prerequisites
- Python 3.12+ for local run
- Docker for container run
- Upstream stack running first (ih-cognee-upstream on 8091)
- Postgres reachable by EM_DB_DSN

## Environment files
- Runtime: .env
- Template: .env.example

Create local env:
- `cd Cognee-Enterprise-Memory`
- `cp .env.example .env`

## Local run
1. Install deps
- `cd Cognee-Enterprise-Memory`
- `pip install -r requirements.txt`

2. Start service
- `python start_server.py`

Health:
- `curl http://localhost:8095/health`

## Docker run (separate EM stack)
Option A (from repository root):
- `cd <repo-root>`
- `docker compose -f Cognee-Enterprise-Memory/docker-compose.yml up -d --build`

Option B (from module directory):
- `cd Cognee-Enterprise-Memory`
- `docker compose -f docker-compose.yml up -d --build`

Health:
- `curl http://localhost:8095/health`

Logs:
- `docker compose -f docker-compose.yml logs -f enterprise-memory`

Stop:
- `docker compose -f docker-compose.yml down`

## Important notes
1. Structural codify path requires upstream route:
- POST /api/v1/code/datapoints

2. Upstream route is mounted by run_upstream_cognee.py via upstream_ext.

3. EM container must have both:
- GitPython installed (python package)
- git executable installed in image

## Useful endpoints
- GET /health
- GET /docs
- POST /api/v1/collections
- POST /api/v1/collections/{id}/files
- POST /api/v1/collections/{id}/cognify
- POST /api/v1/collections/{id}/repos
- POST /api/v1/collections/{id}/codify

## Troubleshooting
1. Codify returns 404 from upstream
- Rebuild cognee-upstream image and confirm wrapper mount log.

2. Codify fails with GitPython error
- Rebuild EM image after Dockerfile changes that install git.

3. Embedding 422/502 during cognify/codify
- Verify upstream .env.docker embedding endpoint/provider/key values.
