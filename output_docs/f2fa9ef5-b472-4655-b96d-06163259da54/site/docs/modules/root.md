# Module — `.`

_Domain hint: `Enterprise AI memory / retrieval-augmented generation infrastructure`_

## Responsibility

Root configuration and infrastructure module for the Enterprise Memory service of the ReInvention.AI Platform. Contains project metadata (`pyproject.toml`, `requirements.txt`, `project.json`), containerization (`Dockerfile`, `docker-compose.yml`), observability configuration (`otel-collector-config.yml`, `prometheus.yml`), environment templates (`.env.example`), governance files (`CODEOWNERS`, `.gitignore`), and architectural documentation (`README.md`, `retrieval_pipeline_flow.md`). Orchestrates the multi-service stack — LiteLLM with PostgreSQL, Redis, Kafka/Zookeeper, Milvus with etcd/MinIO, and a document MinIO — that the enterprise memory service depends on, and defines the Python 3.13 runtime image with OCR/PDF tooling and OpenTelemetry instrumentation exposing port 8000.

## Public surface

- `Dockerfile (enterprise-memory image, port 8000)`
- `docker-compose services: litellm, litellm-db, redis, zookeeper, kafka, etcd, minio, milvus, minio-documents`
- `prometheus scrape targets: prometheus:9090, otel-collector:8889`
- `Nx targets: build, dev, test, lint, type-check, clean`
- `pyproject package: reinvention-ai-enterprise-memory`

## Collaborators

- `event-library`
- `LiteLLM`
- `PostgreSQL`
- `Redis`
- `Kafka/Zookeeper`
- `Milvus`
- `MinIO`
- `OpenTelemetry Collector`
- `Prometheus`
- `Jaeger`
- `Loki`

---

See also: [Modules index](index.md) — every module in this run.
