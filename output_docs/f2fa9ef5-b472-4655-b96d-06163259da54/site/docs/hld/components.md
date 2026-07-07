# code-analyser-repo-dtzxi3xl — Components

The enterprise memory system exhibits zero cyclic dependencies across 47 modules organized into seven distinct layers, with composition concentrated at the root `reinvention_ai_enterprise_memory` module (fan-out of 12) and its `services` submodule (fan-out of 8). This architecture reflects a deliberate layering strategy where shared schema (`models` at fan-in 7) and cross-cutting utilities (`utils` at fan-in 7) anchor the dependency graph, while infrastructure adapters and document processors form a middle tier that six distinct consumers rely upon. The composition root's high fan-out signals that dependency injection and service initialization likely occur at the package boundary, establishing invariants before control flows to domain and application layers.

The symmetry between `core/adapters` and `core/processors` — each with fan-in of 6 — suggests these modules constitute the system's side-effect surface and orchestration layer respectively, with repositories (fan-in 5) providing a data-access boundary that five separate concerns cross. The config module's moderate fan-in (4) indicates it supplies session management and ORM primitives to a constrained subset of the codebase rather than pervasively coupling to every layer. Notably, the test suite exhibits fan-out of 8, reflecting integration test coverage that directly exercises multiple service boundaries rather than relying solely on unit-level mocking.

Concrete module names, layering assignments, and dependency cardinalities are enumerated in the **Component Reference** tables and architectural diagrams below; operational bootstrapping and session lifecycle details appear in **Configuration** and **Operations**.

## Most depended-on components

| Module | Fan-in | Responsibility |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/models` | 7 | Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory syste… |
| `src/reinvention_ai_enterprise_memory/utils` | 7 | Provides a broad collection of cross-cutting utilities that support the enterprise memory system, including… |
| `src/reinvention_ai_enterprise_memory/core/adapters` | 6 | Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton… |
| `src/reinvention_ai_enterprise_memory/core/processors` | 6 | Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that… |
| `src/reinvention_ai_enterprise_memory/repositories` | 5 | Provides the data-access layer for the enterprise memory system, encapsulating all database operations for… |
| `src/reinvention_ai_enterprise_memory/config` | 4 | Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session man… |
| `src/reinvention_ai_auth_shim` | 3 | Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token… |
| `src/reinvention_ai_enterprise_memory/core/vectorstores` | 3 | Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `Ve… |
| `src/reinvention_ai_enterprise_memory/services` | 3 | This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflo… |
| `QATests/config` | 2 | Provides centralized test environment configuration for the QA test suite, defining paths and constants (vi… |
| `src/reinvention_ai_enterprise_memory/core` | 2 | Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primar… |
| `src/reinvention_ai_enterprise_memory/core/chunkers` | 2 | Provides a pluggable text chunking subsystem for splitting documents into retrieval-friendly segments using… |

## Composition roots

_Modules with the highest out-degree — they orchestrate the most collaborators and are the natural place to start a code walk._

| Module | Fan-out |
|---|---|
| `src/reinvention_ai_enterprise_memory` | 12 |
| `src/reinvention_ai_enterprise_memory/services` | 8 |
| `tests` | 8 |
| `src/reinvention_ai_enterprise_memory/services/arc` | 5 |
| `src/reinvention_ai_enterprise_memory/core` | 4 |


---

**Related surfaces.** [Codebase Guide (per-module pages)](../modules/index.md) · [Architecture](architecture.md)
