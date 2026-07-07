# code-analyser-repo-dtzxi3xl — System Context

The system boundary is drawn around a FastAPI application that exposes seven HTTP routes for document ingestion, vector retrieval, and LLM-augmented question answering. External actors interact exclusively through these REST endpoints; authentication is delegated to a composed `reinvention_ai_auth_shim` package that sits at the boundary but is maintained separately. Infrastructure dependencies—Milvus for vector search, Kafka for event streaming, MinIO for object storage, Postgres for relational metadata, Redis for caching—are treated as external systems accessed through the `core/adapters` module (fan-in 6), which encapsulates all socket and protocol concerns. The standalone `event-library` Kafka publisher is a second integration surface, operationally distinct from the main web service but sharing tenancy and event schema assumptions.

Internally, the composition root lives in the top-level `src/reinvention_ai_enterprise_memory` package (out-degree 12), which wires FastAPI lifespan hooks, middleware, and route handlers to the business-logic `services` layer (out-degree 8). That layer orchestrates workflows—ingestion ETL, ARC retrieval enrichment, project lifecycle, purge—by composing adapters, processors (the embedding and LLM pipeline in `core/processors`, fan-in 6), and repositories (fan-in 5). Shared Pydantic schemas in `models` (fan-in 7) and cross-cutting utilities in `utils` (fan-in 7) form the system's vocabulary and prevent coupling between orchestration and infrastructure.

The deployment surface—Kustomize overlays, Helm charts, and environment-variable manifests—and the static knowledge assets (ARC and Method One document sets) are documented in the **Operations** and **Configuration** sections.

## Actors

_No actor mapping detected (business-semantics agent did not run or no actors inferred)._

## External systems

_No external-system hints detected from environment configuration. The service may run entirely against in-process state, or external systems may be referenced through config shapes the heuristic did not match._

## Entry points

| Framework | Routes |
|---|---|
| `fastapi` | 7 |


---

**Related surfaces.** [Reference (every route)](../reference/index.md) · [Concepts (bounded contexts)](../concepts/index.md) · [Configuration](../configuration/index.md)
