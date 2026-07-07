# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Architecture

**Architecture style.** layered modular monolith with a shared-kernel core (acyclic 7-layer stratification: models/adapters/config at the base, repositories and processors above, orchestrators and utils next, then vectorstores/middleware/auth-shim, then services and services/arc, then the FastAPI app and jobs, with tests on top)

Modules (23 of 46 shown) connected by 58 of 58 aggregated import edge(s). Most depended-on: `src/reinvention_ai_enterprise_memory/models` (7), `src/reinvention_ai_enterprise_memory/utils` (7), `src/reinvention_ai_enterprise_memory/core/adapters` (6). Most depending: `src/reinvention_ai_enterprise_memory` (12), `src/reinvention_ai_enterprise_memory/services` (8), `tests` (8). The graph stratifies into 7 topological layer(s). The dependency graph is acyclic.

```mermaid
graph LR
  QATests_RIAI_698["QATests/RIAI-698"]
  QATests_config["QATests/config"]
  QATests_utils["QATests/utils"]
  dev_setup["dev_setup"]
  src_reinvention_ai_auth_shim["src/reinvention_ai_auth_shim"]
  src_reinvention_ai_enterprise_memory["src/reinvention_ai_enterprise_memory"]
  src_reinvention_ai_enterprise_memory_config["src/reinvention_ai_enterprise_memory/config"]
  src_reinvention_ai_enterprise_memory_core["src/reinvention_ai_enterprise_memory/core"]
  src_reinvention_ai_enterprise_memory_core_adapters["src/reinvention_ai_enterprise_memory/core/adapters"]
  src_reinvention_ai_enterprise_memory_core_chunkers["src/reinvention_ai_enterprise_memory/core/chunkers"]
  src_reinvention_ai_enterprise_memory_core_orchestrators["src/reinvention_ai_enterprise_memory/core/orchestrators"]
  src_reinvention_ai_enterprise_memory_core_parsers["src/reinvention_ai_enterprise_memory/core/parsers"]
  src_reinvention_ai_enterprise_memory_core_processors["src/reinvention_ai_enterprise_memory/core/processors"]
  src_reinvention_ai_enterprise_memory_core_topic_modelers["src/reinvention_ai_enterprise_memory/core/topic_modelers"]
  src_reinvention_ai_enterprise_memory_core_vectorstores["src/reinvention_ai_enterprise_memory/core/vectorstores"]
  src_reinvention_ai_enterprise_memory_jobs["src/reinvention_ai_enterprise_memory/jobs"]
  src_reinvention_ai_enterprise_memory_middleware["src/reinvention_ai_enterprise_memory/middleware"]
  src_reinvention_ai_enterprise_memory_models["src/reinvention_ai_enterprise_memory/models"]
  src_reinvention_ai_enterprise_memory_repositories["src/reinvention_ai_enterprise_memory/repositories"]
  src_reinvention_ai_enterprise_memory_services["src/reinvention_ai_enterprise_memory/services"]
  src_reinvention_ai_enterprise_memory_services_arc["src/reinvention_ai_enterprise_memory/services/arc"]
  src_reinvention_ai_enterprise_memory_utils["src/reinvention_ai_enterprise_memory/utils"]
  tests["tests"]
  QATests_RIAI_698 -->|15| QATests_config
  src_reinvention_ai_enterprise_memory_services -->|7| src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services -->|7| src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory_services -->|6| src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_services -->|5| src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_services -->|4| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_services_arc -->|4| src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_repositories -->|3| src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory_services -->|3| src_reinvention_ai_enterprise_memory_core_vectorstores
  tests -->|3| src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory_core_orchestrators -->|2| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_core_vectorstores -->|2| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_repositories -->|2| src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services -->|2| src_reinvention_ai_enterprise_memory_core_orchestrators
  src_reinvention_ai_enterprise_memory_utils -->|2| src_reinvention_ai_enterprise_memory_models
  tests -->|2| src_reinvention_ai_enterprise_memory
  tests -->|2| src_reinvention_ai_enterprise_memory_config
  tests -->|2| src_reinvention_ai_enterprise_memory_models
  tests -->|2| src_reinvention_ai_enterprise_memory_utils
  QATests_RIAI_698 --> QATests_utils
  QATests_utils --> QATests_config
  dev_setup --> src_reinvention_ai_enterprise_memory_models
  dev_setup --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_auth_shim --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_auth_shim
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_vectorstores
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_middleware
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_services_arc
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_auth_shim
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_orchestrators
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_core_orchestrators --> src_reinvention_ai_enterprise_memory_core_chunkers
  src_reinvention_ai_enterprise_memory_core_orchestrators --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_chunkers
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_parsers
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_topic_modelers
  src_reinvention_ai_enterprise_memory_core_vectorstores --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory_core_vectorstores --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_jobs --> src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory_middleware --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_services --> src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_core_vectorstores
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_utils --> src_reinvention_ai_enterprise_memory_repositories
  tests --> src_reinvention_ai_auth_shim
  tests --> src_reinvention_ai_enterprise_memory_core
  tests --> src_reinvention_ai_enterprise_memory_core_processors
```

## Modules at a glance

| Module | Responsibility | Collaborators |
|---|---|---|
| [.](../guide/modules/root.md) | Root configuration and infrastructure module for the Enterprise Memory service of the ReInvention.AI Platform. Contains project metadata… | `event-library`, `LiteLLM`, `PostgreSQL`, `Redis` |
| [.github/workflows](../guide/modules/github__workflows.md) | Defines GitHub Actions CI/CD workflow configurations for the enterprise-memory service. The active workflow (`build-enterprise-memory.yml… | `Accenture-NEU/312826_ci-cd/.github/workflows/py-build-publish.yml`, `Accenture-NEU/312826_ci-cd/.github/workflows/py-k8s-build-deploy.yml` |
| [QATests](../guide/modules/qatests.md) | Houses documentation for the QATests API test suite, providing setup, execution, debugging, and troubleshooting guidance. Currently isola… | — |
| [QATests/RIAI-698](../guide/modules/qatests__riai__698.md) | Houses the RIAI-698 integration test suite covering 14 ingestion scenarios — single/batch file ingestion, versioned vs. non-versioned ing… | `QATests/config`, `QATests/utils` |
| [QATests/config](../guide/modules/qatests__config.md) | Provides centralized test environment configuration for the QA test suite, defining paths and constants (via the `path` module) used by t… | `QATests/RIAI-698`, `QATests/utils` |
| [QATests/testData](../guide/modules/qatests__testdata.md) | Provides static test data fixtures for QA testing, including sample documents in various formats (PDF, DOCX, TXT) such as RFPs, SOPs, SOW… | — |
| [QATests/utils](../guide/modules/qatests__utils.md) | Provides shared test utility helpers for the QA test suite, including an API client (`apiClient.ts`) for making HTTP requests against the… | `QATests/config`, `QATests/RIAI-698` |
| [deploy](../guide/modules/deploy.md) | Provides Helm chart values for deploying the Enterprise Memory service, centralizing environment-specific configuration such as endpoints… | `Redis`, `MinIO`, `Milvus`, `PostgreSQL` |
| [deploy/k8s](../guide/modules/deploy__k8s.md) | Contains Kubernetes deployment manifests for the Enterprise Memory system, currently defining a scheduled `CronJob` that runs the `purge_… | `src.reinvention_ai_enterprise_memory.jobs.purge_runner (runtime invocation target)` |
| [dev_setup](../guide/modules/dev_setup.md) | Development and setup utilities for provisioning and testing the Enterprise Memory ETL system. Handles tenant creation workflows (LiteLLM… | `src/reinvention_ai_enterprise_memory/models`, `src/reinvention_ai_enterprise_memory/repositories` |
| [docs](../guide/modules/docs.md) | Houses developer-facing documentation for the project. Currently contains a single guide, `keycloak-authentication.md`, that explains how… | — |
| [event-library](../guide/modules/event__library.md) | Packages and distributes `reinvention-ai-kafka`, a reusable Kafka producer library intended to be shared across Reinvention AI modules fo… | — |
| [event-library/src/event_library](../guide/modules/event__library__src__event_library.md) | Provides a self-contained Kafka event publishing library that offers a high-level async `send_event` helper for emitting enriched, contex… | — |
| [event-library/tests](../guide/modules/event__library__tests.md) | Provides the unit test suite for the `event_library` module, specifically validating that `send_event` correctly delegates to the underly… | `event_library` |
| [k8s](../guide/modules/k8s.md) | Provides the Kubernetes deployment configuration for the enterprise-memory service using Kustomize. This isolated module contains a `kust… | — |
| [k8s/base](../guide/modules/k8s__base.md) | Provides the base Kustomize overlay of Kubernetes manifests for deploying the `enterprise-memory` application. It bundles a `Namespace`,… | `src.reinvention_ai_enterprise_memory.app`, `src.reinvention_ai_enterprise_memory.services.kafka_consumer_service`, `src.reinvention_ai_enterprise_memory.jobs.purge_runner`, `ingress-nginx` |
| [k8s/base/external-services](../guide/modules/k8s__base__external__services.md) | Provides Kubernetes ExternalName Service definitions that create local DNS aliases within the `enterprise-memory` namespace for infrastru… | `litellm.litellm.svc.cluster.local`, `litellm-postgresql.litellm.svc.cluster.local`, `milvus.reinvention-infra.svc.cluster.local`, `minio.reinvention-infra.svc.cluster.local` |
| [k8s/base/kafka-topic](../guide/modules/k8s__base__kafka__topic.md) | Declares Kubernetes `KafkaTopic` custom resources that provision the Kafka topics used by the document ingestion pipeline: `document.inge… | — |
| [k8s/overlays/development](../guide/modules/k8s__overlays__development.md) | Provides a Kustomize overlay for deploying the enterprise-memory-app to the development Kubernetes environment. It composes the base mani… | `k8s base resources (referenced by kustomization.yaml)` |
| [k8s/overlays/performance](../guide/modules/k8s__overlays__performance.md) | Kustomize overlay that customizes the base Kubernetes manifests for the performance environment of the `enterprise-memory-app`. It patche… | `k8s/base` |
| [k8s/overlays/production](../guide/modules/k8s__overlays__production.md) | Defines the Kustomize production overlay that customizes the base Kubernetes manifests for production deployment. It composes patches to… | `k8s/base` |
| [k8s/overlays/sandbox](../guide/modules/k8s__overlays__sandbox.md) | Defines the Kustomize overlay for the sandbox Kubernetes environment, layering environment-specific patches on top of the base manifests… | `../../base` |
| [k8s/overlays/test](../guide/modules/k8s__overlays__test.md) | Defines the Kustomize overlay for the test environment of the enterprise-memory-app, composing base Kubernetes manifests with test-specif… | `k8s/base` |
| [src/reinvention_ai_auth_shim](../guide/modules/src__reinvention_ai_auth_shim.md) | Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token validation (JWKS fetch/cachin… | `src/reinvention_ai_enterprise_memory/utils`, `src/reinvention_ai_enterprise_memory`, `src/reinvention_ai_enterprise_memory/core`, `tests` |
| [src/reinvention_ai_enterprise_memory](../guide/modules/src__reinvention_ai_enterprise_memory.md) | Top-level package for the Reinvention AI Enterprise Memory service. Hosts the FastAPI application (`app.py`) that wires together the full… | `src/reinvention_ai_auth_shim`, `src/reinvention_ai_enterprise_memory/config`, `src/reinvention_ai_enterprise_memory/core`, `src/reinvention_ai_enterprise_memory/core/adapters` |
| [src/reinvention_ai_enterprise_memory/config](../guide/modules/src__reinvention_ai_enterprise_memory__config.md) | Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session management for tenant/project dat… | `src/reinvention_ai_enterprise_memory/repositories`, `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory`, `tests` |
| [src/reinvention_ai_enterprise_memory/core](../guide/modules/src__reinvention_ai_enterprise_memory__core.md) | Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primary subsystems (`adapters`, `orc… | `src/reinvention_ai_auth_shim`, `src/reinvention_ai_enterprise_memory/core/adapters`, `src/reinvention_ai_enterprise_memory/core/orchestrators`, `src/reinvention_ai_enterprise_memory/core/processors` |
| [src/reinvention_ai_enterprise_memory/core/adapters](../guide/modules/src__reinvention_ai_enterprise_memory__core__adapters.md) | Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton adapter classes for Redis (ca… | `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/services/arc`, `src/reinvention_ai_enterprise_memory/core/orchestrators`, `src/reinvention_ai_enterprise_memory/core/vectorstores` |
| [src/reinvention_ai_enterprise_memory/core/chunkers](../guide/modules/src__reinvention_ai_enterprise_memory__core__chunkers.md) | Provides a pluggable text chunking subsystem for splitting documents into retrieval-friendly segments using multiple strategies (fixed-si… | `src/reinvention_ai_enterprise_memory/core/orchestrators`, `src/reinvention_ai_enterprise_memory/core/processors` |
| [src/reinvention_ai_enterprise_memory/core/orchestrators](../guide/modules/src__reinvention_ai_enterprise_memory__core__orchestrators.md) | Coordinates end-to-end document ingestion pipelines for the enterprise memory system by composing storage, messaging, caching, database,… | `src/reinvention_ai_enterprise_memory/core/adapters`, `src/reinvention_ai_enterprise_memory/core/chunkers`, `src/reinvention_ai_enterprise_memory/core/processors`, `src/reinvention_ai_enterprise_memory/services` |
| [src/reinvention_ai_enterprise_memory/core/parsers](../guide/modules/src__reinvention_ai_enterprise_memory__core__parsers.md) | Provides a pluggable document parsing subsystem that extracts text (and OCR'd image content) from a variety of file formats — PDFs, Offic… | `src/reinvention_ai_enterprise_memory/core/processors` |
| [src/reinvention_ai_enterprise_memory/core/processors](../guide/modules/src__reinvention_ai_enterprise_memory__core__processors.md) | Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that ingests raw document bytes, de… | `src/reinvention_ai_enterprise_memory/core/chunkers`, `src/reinvention_ai_enterprise_memory/core/parsers`, `src/reinvention_ai_enterprise_memory/core/topic_modelers`, `src/reinvention_ai_enterprise_memory/core/orchestrators` |
| [src/reinvention_ai_enterprise_memory/core/ranking](../guide/modules/src__reinvention_ai_enterprise_memory__core__ranking.md) | Provides text ranking capabilities for search and retrieval within the enterprise memory system. Implements the BM25 lexical ranking algo… | — |
| [src/reinvention_ai_enterprise_memory/core/topic_modelers](../guide/modules/src__reinvention_ai_enterprise_memory__core__topic_modelers.md) | Provides a pluggable topic modeling subsystem for the enterprise memory core, defining a common `BaseTopicModeler` interface and multiple… | `src/reinvention_ai_enterprise_memory/core/processors` |
| [src/reinvention_ai_enterprise_memory/core/vectorstores](../guide/modules/src__reinvention_ai_enterprise_memory__core__vectorstores.md) | Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `VectorStoreAdapter` interface an… | `src/reinvention_ai_enterprise_memory/core/adapters`, `src/reinvention_ai_enterprise_memory/repositories`, `src/reinvention_ai_enterprise_memory/utils`, `src/reinvention_ai_enterprise_memory/services` |
| [src/reinvention_ai_enterprise_memory/data/arc/assets](../guide/modules/src__reinvention_ai_enterprise_memory__data__arc__assets.md) | This directory serves as a static JSON asset catalog for the ARC (Asset Registry/Catalog) subsystem of the reinvention AI enterprise memo… | — |
| [src/reinvention_ai_enterprise_memory/data/arc/companions](../guide/modules/src__reinvention_ai_enterprise_memory__data__arc__companions.md) | This module is a static data catalog containing JSON companion briefcase documents for Accenture's Reinvention Console (ARC), an asset-le… | — |
| [src/reinvention_ai_enterprise_memory/data/method_one_plans](../guide/modules/src__reinvention_ai_enterprise_memory__data__method_one_plans.md) | Serves as a static data repository of Method One plan templates, encoded as JSON files, that describe standardized multi-phase engagement… | — |
| [src/reinvention_ai_enterprise_memory/data/method_one_summaries](../guide/modules/src__reinvention_ai_enterprise_memory__data__method_one_summaries.md) | This module is a static data/content directory containing plain-text summary documents describing Method One standard approaches and meth… | — |
| [src/reinvention_ai_enterprise_memory/jobs](../guide/modules/src__reinvention_ai_enterprise_memory__jobs.md) | Provides standalone job runners for the enterprise memory system, currently exposing a one-time project initialization purge operation. D… | `src/reinvention_ai_enterprise_memory/services` |
| [src/reinvention_ai_enterprise_memory/middleware](../guide/modules/src__reinvention_ai_enterprise_memory__middleware.md) | Provides FastAPI/Starlette HTTP middleware for request/response logging and domain-specific event tracking across the enterprise memory a… | `src/reinvention_ai_enterprise_memory/utils`, `src/reinvention_ai_enterprise_memory` |
| [src/reinvention_ai_enterprise_memory/models](../guide/modules/src__reinvention_ai_enterprise_memory__models.md) | Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory system, covering document ingestion… | `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/services/arc`, `src/reinvention_ai_enterprise_memory/repositories`, `src/reinvention_ai_enterprise_memory/utils` |
| [src/reinvention_ai_enterprise_memory/repositories](../guide/modules/src__reinvention_ai_enterprise_memory__repositories.md) | Provides the data-access layer for the enterprise memory system, encapsulating all database operations for tenant configurations, project… | `src/reinvention_ai_enterprise_memory/config`, `src/reinvention_ai_enterprise_memory/models`, `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/core/vectorstores` |
| [src/reinvention_ai_enterprise_memory/services](../guide/modules/src__reinvention_ai_enterprise_memory__services.md) | This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflows for document ingestion, ret… | `src/reinvention_ai_enterprise_memory/models`, `src/reinvention_ai_enterprise_memory/repositories`, `src/reinvention_ai_enterprise_memory/core/processors`, `src/reinvention_ai_enterprise_memory/core/adapters` |
| [src/reinvention_ai_enterprise_memory/services/arc](../guide/modules/src__reinvention_ai_enterprise_memory__services__arc.md) | Implements the ARC (Augmented Retrieval with Companions) service pipeline that enriches vector/BM25 search results with contextual entity… | `src/reinvention_ai_enterprise_memory/core/processors`, `src/reinvention_ai_enterprise_memory/core/adapters`, `src/reinvention_ai_enterprise_memory/core/vectorstores`, `src/reinvention_ai_enterprise_memory/models` |
| [src/reinvention_ai_enterprise_memory/utils](../guide/modules/src__reinvention_ai_enterprise_memory__utils.md) | Provides a broad collection of cross-cutting utilities that support the enterprise memory system, including input validation (`InputValid… | `src/reinvention_ai_enterprise_memory/models`, `src/reinvention_ai_enterprise_memory/repositories`, `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/services/arc` |
| [tests](../guide/modules/tests.md) | Provides the pytest-based test suite for the reinvention AI enterprise memory system, covering unit tests for services (Method One select… | `src/reinvention_ai_enterprise_memory`, `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/config`, `src/reinvention_ai_enterprise_memory/models` |

The full per-module deep dives live under [Codebase Guide](../guide/index.md).
