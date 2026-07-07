# code-analyser-repo-dtzxi3xl — High-Level Design

The Reinvention AI Enterprise Memory service solves a common problem in large consulting organizations: knowledge lives in thousands of documents scattered across projects, and finding the right answer means weeks of manual searching. This platform ingests PDFs, Office files, HTML pages, and other formats, breaks them into searchable chunks, and uses vector embeddings to power fast, context-aware retrieval. When a user asks a question, the system combines traditional keyword search (BM25) with semantic vector lookup across backends like Milvus and Postgres, then enriches results with an LLM-based answering pipeline that reranks and summarizes the most relevant passages.

The codebase is organized as a layered monolith. At the foundation sit shared models and configuration (`src/reinvention_ai_enterprise_memory/models` and `config`), plus adapters that talk to Redis, Kafka, MinIO, and the vector stores (`core/adapters`). Document processing—parsing, chunking, embedding—lives in `core/processors`. Business logic is concentrated in two orchestration layers: `services` coordinates ingestion workflows, project lifecycle management, and scheduled purge jobs, while `services/arc` implements a specialized query pipeline that enriches retrieval with entity lookup and companion assets before handing off to the LLM. Authentication flows through a separate `reinvention_ai_auth_shim` package that wraps Keycloak and JWT validation into reusable FastAPI dependencies.

Each tenant's documents are isolated by project identifiers, and the system enforces time-to-live policies with automated cleanup jobs. Kafka topics carry ingestion events asynchronously, with dead-letter queues for failures and structured logging for observability. The repository also includes Kustomize and Helm manifests for deploying across development, sandbox, test, performance, and production Kubernetes environments, plus static knowledge assets (ARC enrichment data and Method One consulting templates) and a comprehensive pytest suite.

The pages below detail the module dependency graph, external integrations, API routes, and deployment configuration. Together they provide a complete picture of how the platform orchestrates data from upload through embedding storage to retrieval and answer generation.

## System at a glance

| Dimension | Value |
|---|---|
| Architecture style | layered modular monolith with a shared-kernel core (acyclic 7-layer stratification: models/adapters/config at the base, repositories and processors above, orchestrators and utils next, then vectorstores/middleware/auth-shim, then services and services/arc, then the FastAPI app and jobs, with tests on top) |
| Primary domain | Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets |
| Modules | 47 |
| Parsed files | 1972 |
| HTTP routes | 7 |
| Domain entities | 32 |
| Background jobs | 0 |
| Deployment manifests | 0 |
| Bounded contexts | 47 |
| Business capabilities | 47 |

## Dive deeper

- [System context](system-context.md) — what's inside the boundary, what's outside, who talks to it.
- [Components](components.md) — major components, their responsibilities, and the fan-in / fan-out leaders.
- [Architecture](architecture.md) — architectural style, key patterns, layering, and the system diagram.
- [Data flows](data-flows.md) — how requests flow through the system end-to-end for the busiest routes.
- [Integration](integration.md) — external systems this service talks to (DBs, caches, queues, third-party APIs).
- [Deployment](deployment.md) — services, container images, background workers, scaling notes.


---

**Related surfaces.** [Overview](../overview/index.md) · [Codebase Guide](../guide/index.md) · [API Reference](../reference/index.md) · [Operations](../operations/index.md)
