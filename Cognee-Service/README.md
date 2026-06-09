# Cognee-Service

Thin FastAPI proxy in front of upstream Cognee.

This service exposes stable endpoints on port 8090 and forwards to upstream on port 8091.

## What this module runs
- Proxy API on 8090
- Upstream auth handshake (register/login) using service-account credentials
- Forwarding endpoints: add, cognify, search, datasets, graph visualization

## Prerequisites
- Python 3.12+
- Docker (for containerized run)
- Upstream Cognee running at the URL configured in env

## Environment files
- Local/dev: .env
- Docker compose: .env.docker
- Template: .env.example and .env.docker.example

Create docker env from template:
- `cd Cognee-Service`
- `cp .env.docker.example .env.docker`

## Local run (without Docker)
1. Install deps
- `cd Cognee-Service`
- `pip install -r requirements.txt`

2. Create env
- `cp .env.example .env`

3. Start server
- `python -m uvicorn app.main:app --host 0.0.0.0 --port 8090`

## Docker run (as part of upstream stack)
This module is started by cognee-upstream/docker-compose.yml.

Option A (from repository root):
- `cd <repo-root>`
- `docker compose -f cognee-upstream/docker-compose.yml up -d --build cognee-service`

Option B (from module directory):
- `cd cognee-upstream`
- `docker compose -f docker-compose.yml up -d --build cognee-service`

Check health:
- `curl http://localhost:8090/health`

## Key configuration
- COGNEE_SERVICE_HOST, COGNEE_SERVICE_PORT, COGNEE_LOG_LEVEL
- COGNEE_UPSTREAM_URL, COGNEE_UPSTREAM_TIMEOUT
- COGNEE_UPSTREAM_AUTH_EMAIL, COGNEE_UPSTREAM_AUTH_PASSWORD
- COGNEE_UPSTREAM_ADD_PATH, COGNEE_UPSTREAM_COGNIFY_PATH, COGNEE_UPSTREAM_SEARCH_PATH
- COGNEE_UPSTREAM_DATASETS_PATH, COGNEE_UPSTREAM_VISUALIZE_PATH

## Troubleshooting
1. 502 from proxy
- Verify upstream is reachable at COGNEE_UPSTREAM_URL
- Check upstream logs in the cognee-upstream stack

2. 401 from upstream
- Verify service-account email/password in env
- Ensure upstream has ENABLE_BACKEND_ACCESS_CONTROL=true

3. Slow or transient failures
- Tune COGNEE_UPSTREAM_RETRY_ATTEMPTS and connection pool limits
