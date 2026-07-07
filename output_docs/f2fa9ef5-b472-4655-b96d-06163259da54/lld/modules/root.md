# Module — `.` (LLD)

The root module assembles the entire deployment and build topology for the enterprise memory service, exposing a `Dockerfile` that packages a Python 3.13 runtime with OCR and PDF capabilities on port 8000, a `docker-compose.yml` that stands up eleven collaborating services (LiteLLM with PostgreSQL, Redis, Kafka/Zookeeper, Milvus backed by etcd and MinIO, a separate document MinIO, plus the OpenTelemetry Collector, Prometheus, and Jaeger), and Nx targets (`build`, `dev`, `test`, `lint`, `type-check`, `clean`) that drive the monorepo workflow. This module carries zero fan-in and zero fan-out because it sits outside the runtime module graph—it is pure infrastructure and configuration, not executable code that other modules import. Its public surface consists entirely of orchestration artifacts: the container image definition, the multi-service composition, the Prometheus scrape configuration, the Nx build surface, and the `pyproject.toml` package declaration for `reinvention-ai-enterprise-memory`.

Because this module holds project metadata, environment templates (`.env.example`), governance files (`CODEOWNERS`, `.gitignore`), and observability wiring (`otel-collector-config.yml`, `prometheus.yml`), it functions as the composition root for the infrastructure stack while the application's logical composition root lives elsewhere in the codebase. A senior engineer onboarding here will find no Python modules to review—only the contracts that bind the runtime service to its backing stores and telemetry sinks. The Codebase Guide entry for `.` enumerates every configuration file and template that shapes the deployed environment.

_Domain hint: `Enterprise AI memory / retrieval-augmented generation infrastructure`_

## Responsibility

Root configuration and infrastructure module for the Enterprise Memory service of the ReInvention.AI Platform. Contains project metadata (`pyproject.toml`, `requirements.txt`, `project.json`), containerization (`Dockerfile`, `docker-compose.yml`), observability configuration (`otel-collector-config.yml`, `prometheus.yml`), environment templates (`.env.example`), governance files (`CODEOWNERS`, `.gitignore`), and architectural documentation (`README.md`, `retrieval_pipeline_flow.md`). Orchestrates the multi-service stack — LiteLLM with PostgreSQL, Redis, Kafka/Zookeeper, Milvus with etcd/MinIO, and a document MinIO — that the enterprise memory service depends on, and defines the Python 3.13 runtime image with OCR/PDF tooling and OpenTelemetry instrumentation exposing port 8000.

## At a glance

| Dimension | Value |
|---|---|
| Files | 0 |
| Public surface | 5 symbol(s) |
| Collaborators | 11 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `Dockerfile (enterprise-memory image, port 8000)`
- `docker-compose services: litellm, litellm-db, redis, zookeeper, kafka, etcd, minio, milvus, minio-documents`
- `prometheus scrape targets: prometheus:9090, otel-collector:8889`
- `Nx targets: build, dev, test, lint, type-check, clean`
- `pyproject package: reinvention-ai-enterprise-memory`


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/root.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
