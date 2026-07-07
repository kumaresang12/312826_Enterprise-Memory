# Module — `deploy` (LLD)

The `deploy` module sits at the composition root of the infrastructure layer, exporting twenty-three environment variables—`LITELLM_API_KEY`, `REDIS_HOST`, `MINIO_ENDPOINT`, and their peers—that bind the Enterprise Memory service to its backing stores. Unlike application modules that import and re-export symbols, this directory delivers a Helm values file consumed by Kubernetes manifests rather than by Python or TypeScript code, which explains its zero fan-in and zero fan-out in the software dependency graph. The public surface enumerates connection strings and credentials for eight collaborators: Redis, MinIO, Milvus, PostgreSQL, Keycloak, Kafka, LiteLLM, and AWS SSM Parameter Store.

Because `deploy` has no dependent modules and no dependency modules, it remains invisible to static analysis tools that trace `import` statements; its real coupling emerges at deployment time when the Helm chart template substitutes these values into container environment blocks. The single file—`values.yaml`—centralizes every endpoint, port, and secret the service needs, creating a single point of configuration drift if cloud and local targets diverge. Engineers modifying database hostnames or adding new backing services will touch this file and must ensure the corresponding Helm templates consume the new keys.

For the full file inventory and line-level details, consult the **Codebase Guide** entry for `deploy`, which expands the responsibility statement and lists all YAML anchors inside `values.yaml`.

_Domain hint: `Deployment / infrastructure configuration for an Enterprise Memory service`_

## Responsibility

Provides Helm chart values for deploying the Enterprise Memory service, centralizing environment-specific configuration such as endpoints, credentials, and connection parameters for backing infrastructure (Redis, MinIO, Milvus, PostgreSQL, Keycloak, Kafka, LiteLLM, and AWS SSM). Supports both cloud and local development deployment targets. This module is isolated in the code dependency graph — it is consumed by the Helm/Kubernetes deployment tooling rather than by application code.

## At a glance

| Dimension | Value |
|---|---|
| Files | 1 |
| Public surface | 23 symbol(s) |
| Collaborators | 8 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `LITELLM_API_KEY`
- `LITELLM_DB_URL`
- `LITELLM_PROXY_URL`
- `REDIS_HOST`
- `REDIS_PORT`
- `REDIS_PASSWORD`
- `MINIO_ENDPOINT`
- `MINIO_EXTERNAL_ENDPOINT`
- `MINIO_REGION`
- `MINIO_ACCESS_KEY`
- `MINIO_SECRET_KEY`
- `MILVUS_ENDPOINT`
- `POSTGRES_HOST`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_PORT`
- `ENVIRONMENT_URL`
- `KEYCLOAK_URL`
- `KEYCLOAK_REALM`
- `KEYCLOAK_CLIENT_ID`
- `KEYCLOAK_CLIENT_SECRET`
- `KAFKA_BROKERS`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `deploy/values.yaml` | This Helm values configuration file defines environment-specific deployment parameters for the En… | `LITELLM_API_KEY`, `LITELLM_DB_URL`, `LITELLM_PROXY_URL`, … (+20) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/deploy.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
