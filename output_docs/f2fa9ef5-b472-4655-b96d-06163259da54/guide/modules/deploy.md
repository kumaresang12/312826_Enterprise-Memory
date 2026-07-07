# Module — `deploy`

_Domain hint: `Deployment / infrastructure configuration for an Enterprise Memory service`_

## Responsibility

Provides Helm chart values for deploying the Enterprise Memory service, centralizing environment-specific configuration such as endpoints, credentials, and connection parameters for backing infrastructure (Redis, MinIO, Milvus, PostgreSQL, Keycloak, Kafka, LiteLLM, and AWS SSM). Supports both cloud and local development deployment targets. This module is isolated in the code dependency graph — it is consumed by the Helm/Kubernetes deployment tooling rather than by application code.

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

## Collaborators

- `Redis`
- `MinIO`
- `Milvus`
- `PostgreSQL`
- `Keycloak`
- `Kafka`
- `LiteLLM`
- `AWS SSM Parameter Store`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `deploy/values.yaml` | This Helm values configuration file defines environment-specific deployment parameters for the En… | `LITELLM_API_KEY`, `LITELLM_DB_URL`, `LITELLM_PROXY_URL`, … (+20) |

---

See also: [Modules index](index.md) — every module in this run.
