# cognee-upstream

Containerized upstream Cognee runtime used by Cognee-Service and Cognee-Enterprise-Memory.

This module starts two containers via its compose file:
- ih-cognee-upstream on 8091
- ih-cognee-service on 8090

## Prerequisites
- Docker with compose plugin

## Environment files
- Upstream runtime: .env.docker
- Upstream template: .env.docker.example
- Proxy runtime: ../Cognee-Service/.env.docker
- Proxy template: ../Cognee-Service/.env.docker.example

Create env files:
- `cd cognee-upstream`
- `cp .env.docker.example .env.docker`
- `cp ../Cognee-Service/.env.docker.example ../Cognee-Service/.env.docker`

## Run
Option A (from repository root):
- `cd <repo-root>`
- `docker compose -f cognee-upstream/docker-compose.yml up -d --build`

Option B (from module directory):
- `cd cognee-upstream`
- `docker compose -f docker-compose.yml up -d --build`

Check health:
- `curl http://localhost:8091`
- `curl http://localhost:8090/health`

Logs:
- `docker compose -f docker-compose.yml logs -f cognee-upstream`
- `docker compose -f docker-compose.yml logs -f cognee-service`

Stop:
- `docker compose -f docker-compose.yml down`

## Important behavior
- Upstream container launches Cognee through run_upstream_cognee.py.
- The structural-code wrapper route is mounted at /api/v1/code/datapoints.
- That wrapper requires upstream_ext to exist in the upstream image.

## Troubleshooting
1. POST /api/v1/code/datapoints returns 404
- Rebuild upstream image without cache:
  docker compose -f cognee-upstream/docker-compose.yml build --no-cache cognee-upstream
- Restart container and check logs for wrapper mount message.

2. Embedding failures (422/502)
- Verify EMBEDDING_PROVIDER, EMBEDDING_ENDPOINT, EMBEDDING_API_KEY.
- Ensure endpoint/key are non-empty literal values in .env.docker.

3. Auth failures from proxy
- Verify ENABLE_BACKEND_ACCESS_CONTROL=true and REQUIRE_AUTHENTICATION=true in upstream env.
