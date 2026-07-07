# code-analyser-repo-dtzxi3xl — Low-Level Design

The Reinvention AI Enterprise Memory system comprises 47 modules arranged in a strict 7-layer acyclic stratification, with zero cyclic strongly-connected components — a clean hierarchical design that partitions infrastructure concerns, business logic, and API presentation. At the base sit `models` and `config`, which export the Pydantic schema vocabulary and environment-driven settings to seven downstream consumers each. One layer up, `core/adapters` and `core/processors` (both fan-in 6) encapsulate all side-effect surfaces: Redis caching, Kafka events, MinIO object storage, Milvus vector queries, Postgres persistence, and the embedding/LLM processing pipeline. The `repositories` module (fan-in 5) consumes these adapters to supply database-access methods, forming the data-access layer. Above that, `utils` (fan-in 7) provides cross-cutting helpers — validation, event emission, cache metrics, retrieval utilities — that orchestrators and services depend on without creating layering violations.

The composition root is `src/reinvention_ai_enterprise_memory` (out-degree 12), which wires the FastAPI application, depends on `services` (out-degree 8) and `services/arc` (out-degree 5) for business workflows (ingestion, retrieval, project lifecycle, ARC-specific enrichment), and re-exports the `core` facade (out-degree 4). Eight modules carry degraded summaries, signaling incomplete documentation; the substrate does not expose a public-surface catalog for those paths. Authentication is delegated to a separate `reinvention_ai_auth_shim` package composed at the app boundary, and the `tests` module (out-degree 8) exercises the stack from the top down. The repo also ships an independent `event-library` Kafka publisher, Kustomize/Helm overlays, and static knowledge assets for ARC and Method One.

For the higher-level component view and domain narrative, see the [HLD Components](../hld/components.html) page, which maps these 47 modules onto coarser architectural boundaries.

## Modular structure at a glance

| Dimension | Value |
|---|---|
| Modules | 47 |
| Degraded summaries | 8 |
| Dependency edges | 58 |
| Acyclic | yes |
| Topological layers | 7 |
| Cycles | 0 |
| Per-module pages emitted | 47 |

## Top fan-in modules

_Modules with the most dependents — these are the natural stable APIs of the system. Editing them ripples furthest._

| Module | Fan-in |
|---|---|
| [`src/reinvention_ai_enterprise_memory/models`](modules/src__reinvention_ai_enterprise_memory__models.md) | 7 |
| [`src/reinvention_ai_enterprise_memory/utils`](modules/src__reinvention_ai_enterprise_memory__utils.md) | 7 |
| [`src/reinvention_ai_enterprise_memory/core/adapters`](modules/src__reinvention_ai_enterprise_memory__core__adapters.md) | 6 |
| [`src/reinvention_ai_enterprise_memory/core/processors`](modules/src__reinvention_ai_enterprise_memory__core__processors.md) | 6 |
| [`src/reinvention_ai_enterprise_memory/repositories`](modules/src__reinvention_ai_enterprise_memory__repositories.md) | 5 |
| [`src/reinvention_ai_enterprise_memory/config`](modules/src__reinvention_ai_enterprise_memory__config.md) | 4 |
| [`src/reinvention_ai_auth_shim`](modules/src__reinvention_ai_auth_shim.md) | 3 |
| [`src/reinvention_ai_enterprise_memory/core/vectorstores`](modules/src__reinvention_ai_enterprise_memory__core__vectorstores.md) | 3 |

## Composition roots

_Modules with the most outgoing dependencies — they orchestrate the most collaborators and are the natural place to start a code walk._

| Module | Fan-out |
|---|---|
| [`src/reinvention_ai_enterprise_memory`](modules/src__reinvention_ai_enterprise_memory.md) | 12 |
| [`src/reinvention_ai_enterprise_memory/services`](modules/src__reinvention_ai_enterprise_memory__services.md) | 8 |
| [`tests`](modules/tests.md) | 8 |
| [`src/reinvention_ai_enterprise_memory/services/arc`](modules/src__reinvention_ai_enterprise_memory__services__arc.md) | 5 |
| [`src/reinvention_ai_enterprise_memory/core`](modules/src__reinvention_ai_enterprise_memory__core.md) | 4 |

## All modules

| Module | Responsibility |
|---|---|
| [.](modules/root.md) | Root configuration and infrastructure module for the Enterprise Memory service of the ReInvention.AI Platfo… |
| [.github/workflows](modules/github__workflows.md) | Defines GitHub Actions CI/CD workflow configurations for the enterprise-memory service. The active workflow… |
| [QATests](modules/qatests.md) | Houses documentation for the QATests API test suite, providing setup, execution, debugging, and troubleshoo… |
| [QATests/RIAI-698](modules/qatests__riai__698.md) ⚠️ | Houses the RIAI-698 integration test suite covering 14 ingestion scenarios — single/batch file ingestion, v… |
| [QATests/config](modules/qatests__config.md) | Provides centralized test environment configuration for the QA test suite, defining paths and constants (vi… |
| [QATests/testData](modules/qatests__testdata.md) | Provides static test data fixtures for QA testing, including sample documents in various formats (PDF, DOCX… |
| [QATests/utils](modules/qatests__utils.md) ⚠️ | Provides shared test utility helpers for the QA test suite, including an API client (`apiClient.ts`) for ma… |
| [deploy](modules/deploy.md) | Provides Helm chart values for deploying the Enterprise Memory service, centralizing environment-specific c… |
| [deploy/k8s](modules/deploy__k8s.md) | Contains Kubernetes deployment manifests for the Enterprise Memory system, currently defining a scheduled `… |
| [dev_setup](modules/dev_setup.md) | Development and setup utilities for provisioning and testing the Enterprise Memory ETL system. Handles tena… |
| [docs](modules/docs.md) | Houses developer-facing documentation for the project. Currently contains a single guide, `keycloak-authent… |
| [event-library](modules/event__library.md) | Packages and distributes `reinvention-ai-kafka`, a reusable Kafka producer library intended to be shared ac… |
| [event-library/src/event_library](modules/event__library__src__event_library.md) | Provides a self-contained Kafka event publishing library that offers a high-level async `send_event` helper… |
| [event-library/tests](modules/event__library__tests.md) | Provides the unit test suite for the `event_library` module, specifically validating that `send_event` corr… |
| [k8s](modules/k8s.md) | Provides the Kubernetes deployment configuration for the enterprise-memory service using Kustomize. This is… |
| [k8s/base](modules/k8s__base.md) | Provides the base Kustomize overlay of Kubernetes manifests for deploying the `enterprise-memory` applicati… |
| [k8s/base/external-services](modules/k8s__base__external__services.md) | Provides Kubernetes ExternalName Service definitions that create local DNS aliases within the `enterprise-m… |
| [k8s/base/kafka-topic](modules/k8s__base__kafka__topic.md) | Declares Kubernetes `KafkaTopic` custom resources that provision the Kafka topics used by the document inge… |
| [k8s/overlays/development](modules/k8s__overlays__development.md) | Provides a Kustomize overlay for deploying the enterprise-memory-app to the development Kubernetes environm… |
| [k8s/overlays/performance](modules/k8s__overlays__performance.md) | Kustomize overlay that customizes the base Kubernetes manifests for the performance environment of the `ent… |
| [k8s/overlays/production](modules/k8s__overlays__production.md) | Defines the Kustomize production overlay that customizes the base Kubernetes manifests for production deplo… |
| [k8s/overlays/sandbox](modules/k8s__overlays__sandbox.md) | Defines the Kustomize overlay for the sandbox Kubernetes environment, layering environment-specific patches… |
| [k8s/overlays/test](modules/k8s__overlays__test.md) | Defines the Kustomize overlay for the test environment of the enterprise-memory-app, composing base Kuberne… |
| [src/reinvention_ai_auth_shim](modules/src__reinvention_ai_auth_shim.md) | Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token… |
| [src/reinvention_ai_enterprise_memory](modules/src__reinvention_ai_enterprise_memory.md) | Top-level package for the Reinvention AI Enterprise Memory service. Hosts the FastAPI application (`app.py`… |
| [src/reinvention_ai_enterprise_memory/config](modules/src__reinvention_ai_enterprise_memory__config.md) | Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session man… |
| [src/reinvention_ai_enterprise_memory/core](modules/src__reinvention_ai_enterprise_memory__core.md) | Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primar… |
| [src/reinvention_ai_enterprise_memory/core/adapters](modules/src__reinvention_ai_enterprise_memory__core__adapters.md) | Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton… |
| [src/reinvention_ai_enterprise_memory/core/chunkers](modules/src__reinvention_ai_enterprise_memory__core__chunkers.md) | Provides a pluggable text chunking subsystem for splitting documents into retrieval-friendly segments using… |
| [src/reinvention_ai_enterprise_memory/core/orchestrators](modules/src__reinvention_ai_enterprise_memory__core__orchestrators.md) | Coordinates end-to-end document ingestion pipelines for the enterprise memory system by composing storage,… |
| [src/reinvention_ai_enterprise_memory/core/parsers](modules/src__reinvention_ai_enterprise_memory__core__parsers.md) | Provides a pluggable document parsing subsystem that extracts text (and OCR'd image content) from a variety… |
| [src/reinvention_ai_enterprise_memory/core/processors](modules/src__reinvention_ai_enterprise_memory__core__processors.md) | Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that… |
| [src/reinvention_ai_enterprise_memory/core/ranking](modules/src__reinvention_ai_enterprise_memory__core__ranking.md) | Provides text ranking capabilities for search and retrieval within the enterprise memory system. Implements… |
| [src/reinvention_ai_enterprise_memory/core/topic_modelers](modules/src__reinvention_ai_enterprise_memory__core__topic_modelers.md) | Provides a pluggable topic modeling subsystem for the enterprise memory core, defining a common `BaseTopicM… |
| [src/reinvention_ai_enterprise_memory/core/vectorstores](modules/src__reinvention_ai_enterprise_memory__core__vectorstores.md) | Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `Ve… |
| [src/reinvention_ai_enterprise_memory/data/arc/assets](modules/src__reinvention_ai_enterprise_memory__data__arc__assets.md) ⚠️ | This directory serves as a static JSON asset catalog for the ARC (Asset Registry/Catalog) subsystem of the… |
| [src/reinvention_ai_enterprise_memory/data/arc/companions](modules/src__reinvention_ai_enterprise_memory__data__arc__companions.md) ⚠️ | This module is a static data catalog containing JSON companion briefcase documents for Accenture's Reinvent… |
| [src/reinvention_ai_enterprise_memory/data/method_one_plans](modules/src__reinvention_ai_enterprise_memory__data__method_one_plans.md) | Serves as a static data repository of Method One plan templates, encoded as JSON files, that describe stand… |
| [src/reinvention_ai_enterprise_memory/data/method_one_summaries](modules/src__reinvention_ai_enterprise_memory__data__method_one_summaries.md) ⚠️ | This module is a static data/content directory containing plain-text summary documents describing Method On… |
| [src/reinvention_ai_enterprise_memory/jobs](modules/src__reinvention_ai_enterprise_memory__jobs.md) | Provides standalone job runners for the enterprise memory system, currently exposing a one-time project ini… |
| [src/reinvention_ai_enterprise_memory/middleware](modules/src__reinvention_ai_enterprise_memory__middleware.md) | Provides FastAPI/Starlette HTTP middleware for request/response logging and domain-specific event tracking… |
| [src/reinvention_ai_enterprise_memory/models](modules/src__reinvention_ai_enterprise_memory__models.md) ⚠️ | Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory syste… |
| [src/reinvention_ai_enterprise_memory/repositories](modules/src__reinvention_ai_enterprise_memory__repositories.md) | Provides the data-access layer for the enterprise memory system, encapsulating all database operations for… |
| [src/reinvention_ai_enterprise_memory/services](modules/src__reinvention_ai_enterprise_memory__services.md) ⚠️ | This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflo… |
| [src/reinvention_ai_enterprise_memory/services/arc](modules/src__reinvention_ai_enterprise_memory__services__arc.md) | Implements the ARC (Augmented Retrieval with Companions) service pipeline that enriches vector/BM25 search… |
| [src/reinvention_ai_enterprise_memory/utils](modules/src__reinvention_ai_enterprise_memory__utils.md) | Provides a broad collection of cross-cutting utilities that support the enterprise memory system, including… |
| [tests](modules/tests.md) ⚠️ | Provides the pytest-based test suite for the reinvention AI enterprise memory system, covering unit tests f… |


---

**Related surfaces.** [HLD Components](../hld/components.md) · [HLD Architecture](../hld/architecture.md) · [Codebase Guide](../modules/index.md)
