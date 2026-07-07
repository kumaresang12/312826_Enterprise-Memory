# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Bounded contexts

A bounded context is a self-consistent area of the domain — its own language, its own rules, its own model boundaries. Modules within a context speak the same dialect; modules across contexts may use the same word for different concepts (e.g. `Customer` in Billing vs Support). Sourced from the business-semantics agent's domain rollup; descriptions are LLM-derived against the modules it groups.

## `authentication and authorization (oidc/jwt shim for enterprise ai memory services)`

Modules participating in the 'authentication and authorization (oidc/jwt shim for enterprise ai memory services)' domain.

**Modules in this context:**

- `src/reinvention_ai_auth_shim`

**Capabilities (1):**

- **reinvention_ai_auth_shim** — Provides a reusable authentication/authorization shim for FastAPI-based services, bundling JWT bearer-token validation (JWKS fetch/caching against Keycloak), token-claim modeling, OAuth 2.0 token exchange, and a pluggable authorization `check_decision` layer behind an `AuthShimMiddleware` that enforces access control and attaches claims to request state. It is consumed by `src/reinvention_ai_enterprise_memory` and its `core` submodule (and exercised by `tests`) to secure enterprise-memory HTTP endpoints, and it emits auth events via `src/reinvention_ai_enterprise_memory/utils` event emitters.

## `ci/cd automation for the enterprise-memory service`

Modules participating in the 'ci/cd automation for the enterprise-memory service' domain.

**Modules in this context:**

- `.github/workflows`

**Capabilities (1):**

- **workflows** — Defines GitHub Actions CI/CD workflow configurations for the enterprise-memory service. The active workflow (`build-enterprise-memory.yml`) delegates to a reusable Python build-and-publish workflow hosted in the shared `Accenture-NEU/312826_ci-cd` repository, while an archived `.old` variant preserves a prior Kubernetes build-and-deploy pipeline with manual environment selection. This module is isolated in the dependency graph and serves purely as build/release automation configuration rather than runtime code.

## `data ingestion qa / integration testing`

Modules participating in the 'data ingestion qa / integration testing' domain.

**Modules in this context:**

- `QATests/RIAI-698`

**Capabilities (1):**

- **RIAI-698** — Houses the RIAI-698 integration test suite covering 14 ingestion scenarios — single/batch file ingestion, versioned vs. non-versioned ingestion, dynamic table naming, mandatory header validation, source identification, response contract consistency, error handling, batch mode handling, backward compatibility, optional observability, reliability/performance, security & tenant isolation. The suite is anchored by `riai698.shared.ts`, which centralizes TypeScript interfaces for ingestion, batch, persistence, metadata, and retrieval API responses shared across all specs. It composes utilities from `QATests/utils` (e.g., `apiClient`, `fileHelper`) and reads environment from `QATests/config/test.config` to drive end-to-end validation of the ingestion pipeline.

## `deployment / infrastructure configuration for an enterprise memory service`

Modules participating in the 'deployment / infrastructure configuration for an enterprise memory service' domain.

**Modules in this context:**

- `deploy`

**Capabilities (1):**

- **deploy** — Provides Helm chart values for deploying the Enterprise Memory service, centralizing environment-specific configuration such as endpoints, credentials, and connection parameters for backing infrastructure (Redis, MinIO, Milvus, PostgreSQL, Keycloak, Kafka, LiteLLM, and AWS SSM). Supports both cloud and local development deployment targets. This module is isolated in the code dependency graph — it is consumed by the Helm/Kubernetes deployment tooling rather than by application code.

## `developer documentation / authentication (keycloak, jwt, rbac)`

Modules participating in the 'developer documentation / authentication (keycloak, jwt, rbac)' domain.

**Modules in this context:**

- `docs`

**Capabilities (1):**

- **Houses developer-facing documentation for the project** — Houses developer-facing documentation for the project. Currently contains a single guide, `keycloak-authentication.md`, that explains how Keycloak JWT authentication is integrated into the Enterprise Memory API, including token acquisition, validation flow, role-based access control configuration, and quick-start instructions. This module is isolated in the dependency graph and has no code collaborators.

## `devops/tenant provisioning for a multi-tenant enterprise memory/rag system`

Modules participating in the 'devops/tenant provisioning for a multi-tenant enterprise memory/rag system' domain.

**Modules in this context:**

- `dev_setup`

**Capabilities (1):**

- **dev_setup** — Development and setup utilities for provisioning and testing the Enterprise Memory ETL system. Handles tenant creation workflows (LiteLLM team setup, API key generation, tenant configuration persistence via `src/reinvention_ai_enterprise_memory/repositories` and `src/reinvention_ai_enterprise_memory/models`), provides test scripts for ingestion endpoints, and contains runtime configuration artifacts (LiteLLM proxy YAML, OpenAPI specification) that document and configure the deployed system.

## `document ingestion messaging infrastructure (kafka topic provisioning)`

Modules participating in the 'document ingestion messaging infrastructure (kafka topic provisioning)' domain.

**Modules in this context:**

- `k8s/base/kafka-topic`

**Capabilities (1):**

- **kafka-topic** — Declares Kubernetes `KafkaTopic` custom resources that provision the Kafka topics used by the document ingestion pipeline: `document.ingestion.events` (primary event stream with 7-day retention and delete cleanup policy) and `document.ingestion.dlq` (dead-letter queue with 30-day retention and compact cleanup policy). This is an isolated base manifest layer with no in-repo module dependencies, intended to be applied to a cluster running the Strimzi (or equivalent) Kafka operator.

## `document preprocessing / text segmentation for rag and enterprise memory pipelines`

Modules participating in the 'document preprocessing / text segmentation for rag and enterprise memory pipelines' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/chunkers`

**Capabilities (1):**

- **chunkers** — Provides a pluggable text chunking subsystem for splitting documents into retrieval-friendly segments using multiple strategies (fixed-size, sentence, paragraph, token-based, recursive, meaningful, heading-aware, hierarchical, and semantic). All concrete chunkers implement the `BaseChunker` interface and are discoverable via `ChunkerFactory`, which maps strategy names to implementations and supports dynamic registration. Consumed by `core/orchestrators` and `core/processors` to segment ingested content prior to embedding, indexing, or downstream processing.

## `enterprise ai knowledge/memory platform — multi-tenant document ingestion and retrieval-augmented generation (rag)`

Modules participating in the 'enterprise ai knowledge/memory platform — multi-tenant document ingestion and retrieval-augmented generation (rag)' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory`

**Capabilities (1):**

- **Top-level package for the Reinvention AI Enterprise Memory service** — Top-level package for the Reinvention AI Enterprise Memory service. Hosts the FastAPI application (`app.py`) that wires together the full enterprise memory stack — exposing REST endpoints for document ingestion, retrieval, project initialization, and cache metrics — by composing adapters from `core/adapters`, document/query pipelines from `core/processors` and `core/vectorstores`, request/response schemas from `models`, database configuration from `config`, request logging from `middleware`, and authentication from the external `reinvention_ai_auth_shim`. It also depends on sibling service, repository, and utility packages (ingestion, project, LLM answer/rerank, Redis cache, ARC pipeline, validators, event emitters, cache metrics) to orchestrate the multi-tenant memory workflow. Consumed downstream by `tests`.

## `enterprise ai memory / knowledge management platform`

Modules participating in the 'enterprise ai memory / knowledge management platform' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core`

**Capabilities (1):**

- **core** — Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primary subsystems (`adapters`, `orchestrators`, `processors`) into a unified namespace, and providing an authentication integration layer that wires in `reinvention_ai_auth_shim` for API auth. It is consumed by the top-level `reinvention_ai_enterprise_memory` package and `tests`, and composes functionality from its internal `adapters`, `orchestrators`, and `processors` submodules together with the external `reinvention_ai_auth_shim`.

## `enterprise ai memory / rag infrastructure integration layer`

Modules participating in the 'enterprise ai memory / rag infrastructure integration layer' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/adapters`

**Capabilities (1):**

- **adapters** — Encapsulates all external infrastructure integrations for the enterprise memory system, providing singleton adapter classes for Redis (caching/queuing), Kafka (event publishing with DLQ and retries), MinIO (document/object storage with presigned URLs), Milvus (vector storage with hybrid dense/sparse search), and PostgreSQL (raw document and conversation persistence). Exposes lazy-loading factory functions (`get_redis_adapter`, `get_kafka_producer`, `get_minio_adapter`, `get_milvus_adapter`, `get_postgres_raw_adapter`) via its `__init__` to defer expensive client initialization. Serves as the infrastructure boundary consumed by higher-level layers including `services`, `services/arc`, `core/orchestrators`, and `core/vectorstores`, isolating them from vendor-specific client APIs.

## `enterprise ai memory / rag platform — shared infrastructure utilities (validation, observability, caching, ingestion, retrieval helpers) for a multi-tenant document ingestion and retrieval system`

Modules participating in the 'enterprise ai memory / rag platform — shared infrastructure utilities (validation, observability, caching, ingestion, retrieval helpers) for a multi-tenant document ingestion and retrieval system' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/utils`

**Capabilities (1):**

- **utils** — Provides a broad collection of cross-cutting utilities that support the enterprise memory system, including input validation (`InputValidator`, FastAPI header validators), ZIP archive ingestion, query normalization and cache-key generation, deduplication of retrieved chunks, cache performance metrics tracking, retrieval helpers (env parsing, collection name resolution), Method One summary/plan loading, LiteLLM team info lookup, and a comprehensive event emission layer for observability across ingestion, retrieval, auth, ARC, and API lifecycle events. It draws domain types from `models` and tenant/project lookups from `repositories`, and is consumed widely by `services` (including `services/arc`), `middleware`, `core/vectorstores`, the top-level `reinvention_ai_enterprise_memory` package, `reinvention_ai_auth_shim`, and `tests`.

## `enterprise ai memory / retrieval-augmented generation (rag) with entity-aware context enrichment`

Modules participating in the 'enterprise ai memory / retrieval-augmented generation (rag) with entity-aware context enrichment' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/services/arc`

**Capabilities (1):**

- **arc** — Implements the ARC (Augmented Retrieval with Companions) service pipeline that enriches vector/BM25 search results with contextual entity metadata. It orchestrates a multi-stage flow — query relevance classification, LLM-based query optimization into sub-queries, hybrid chunk retrieval, entity (solution/asset) identification and ranking, companion JSON loading with section filtering, and token-budget enforcement — by composing LLM `processors` for reasoning, `vectorstores`/`adapters` (Milvus BM25) for retrieval, `models.arc_retrieval` for typed results, and `utils.retrieval_utils` for shared helpers. Consumed by the top-level `reinvention_ai_enterprise_memory` package as the primary retrieval enrichment service.

## `enterprise ai memory / retrieval-augmented generation infrastructure`

Modules participating in the 'enterprise ai memory / retrieval-augmented generation infrastructure' domain.

**Modules in this context:**

- `.`

**Capabilities (1):**

- **.** — Root configuration and infrastructure module for the Enterprise Memory service of the ReInvention.AI Platform. Contains project metadata (`pyproject.toml`, `requirements.txt`, `project.json`), containerization (`Dockerfile`, `docker-compose.yml`), observability configuration (`otel-collector-config.yml`, `prometheus.yml`), environment templates (`.env.example`), governance files (`CODEOWNERS`, `.gitignore`), and architectural documentation (`README.md`, `retrieval_pipeline_flow.md`). Orchestrates the multi-service stack — LiteLLM with PostgreSQL, Redis, Kafka/Zookeeper, Milvus with etcd/MinIO, and a document MinIO — that the enterprise memory service depends on, and defines the Python 3.13 runtime image with OCR/PDF tooling and OpenTelemetry instrumentation exposing port 8000.

## `enterprise consulting / delivery methodology knowledge base (method one plan templates for transformation, migration, managed services, and implementation engagements)`

Modules participating in the 'enterprise consulting / delivery methodology knowledge base (method one plan templates for transformation, migration, managed services, and implementation engagements)' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/data/method_one_plans`

**Capabilities (1):**

- **method_one_plans** — Serves as a static data repository of Method One plan templates, encoded as JSON files, that describe standardized multi-phase engagement methodologies for a wide range of consulting and delivery offerings (application migration/modernization, managed services, ERP/CRM implementations such as SAP, Oracle Fusion, Salesforce, Dynamics 365, data platform work, generative AI delivery, security/identity, responsible AI, cost/productivity reinvention, transformation roadmaps, etc.). Each file exposes a uniform schema of ordered steps with `stepNumber`, `stepName`, `stepDescription`, `phase`, and `methodGroup` fields, providing reference plans that other parts of the enterprise memory system can load and reason over. The module is isolated in the dependency graph (no fan-in/fan-out), meaning it is pure data consumed at runtime rather than imported as code.

## `enterprise consulting asset catalog (accenture/aws reinvention) — industry solutions, accelerators, and diagnostics across cross-industry business domains`

Modules participating in the 'enterprise consulting asset catalog (accenture/aws reinvention) — industry solutions, accelerators, and diagnostics across cross-industry business domains' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/data/arc/assets`

**Capabilities (1):**

- **assets** — This directory serves as a static JSON asset catalog for the ARC (Asset Registry/Catalog) subsystem of the reinvention AI enterprise memory. It contains thousands of individual JSON files, each describing a distinct enterprise asset (product, platform, accelerator, framework, assessment tool, diagnostic, connector, industry solution, or reference architecture) with standardized metadata such as `name`, `slug`, `em_slug`, `catalog_links`, `client_stories`, `benefits`, `description`, `contacts`, `solutions`, and `metadata`. The assets span a wide range of business domains including SAP/Oracle/Salesforce/Workday industry solutions, GenAI accelerators (GenWizard, AI Refinery, Harmoni), supply chain and procurement tools (SynOps, Blue Yonder, Kinaxis), sustainability and ESG platforms, cybersecurity (mySecurity suite), financial services solutions (banking, capital markets, insurance, payments), industry data models (AUDMs), Business Process Models (BPM), Value Trees & KPIs, Enterprise Technology Blueprints, and Capability Assessment Models across virtually every industry vertical (aerospace/defense, automotive, banking, chemicals, communications & media, consumer goods, energy, health, high tech, industrial, insurance, life sciences, natural resources, public services, retail, travel, utilities). This module is isolated in the dependency graph (no fan-in or fan-out), functioning as a pure data repository consumed by higher-level catalog, search, retrieval, or AI-augmented recommendation components elsewhere in the enterprise memory system.

## `enterprise consulting delivery methodologies / knowledge base for ai-powered enterprise memory`

Modules participating in the 'enterprise consulting delivery methodologies / knowledge base for ai-powered enterprise memory' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/data/method_one_summaries`

**Capabilities (1):**

- **method_one_summaries** — This module is a static data/content directory containing plain-text summary documents describing Method One standard approaches and methodologies used by the Reinvention AI Enterprise Memory system. Each file documents a specific enterprise consulting delivery methodology — spanning managed services (Application, Infrastructure, Operations, Unified), migrations and modernizations (rehosting, replatforming, data platform), custom software development (fixed-scope and agile), ERP and package implementations (Dynamics 365, SAP Core, Oracle Fusion, Salesforce, eCommerce), transformation frameworks (Art of Reinvention, Cost & Productivity Reinvention, Transformation Strategy & Integrated Roadmap, Journey to Reinvented Operations), specialized domains (Generative AI Agent Delivery, Responsible AI, Identity Security, CTEM, Infrastructure Vulnerability Management, MES, PLM). The directory is isolated in the dependency graph (no code fan-in/fan-out), functioning as a reference corpus — likely consumed at runtime via file/data loading elsewhere in the package to provide methodology knowledge to AI enterprise memory features.

## `enterprise consulting knowledge management — accenture reinvention console asset-led journey companion catalog spanning industry and cross-industry transformation offerings`

Modules participating in the 'enterprise consulting knowledge management — accenture reinvention console asset-led journey companion catalog spanning industry and cross-industry transformation offerings' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/data/arc/companions`

**Capabilities (1):**

- **companions** — This module is a static data catalog containing JSON companion briefcase documents for Accenture's Reinvention Console (ARC), an asset-led journey system. Each file describes a distinct business/industry journey — such as `accelerate-clinical-solution`, `advanced-ai`, `cybersecurity`, `payments-transformation`, `net-zero-transition`, `enterprise-transformation-on-sap-technologies`, and ~150 others — using a consistent schema of `slug`, `name`, `uid`, `deep_link`, `last_modified`, `journey_title`, `industries`, `services`, `offerings`, `experts`, `experts_deep_link`, `kx_documents`, `asset_summary`, and `assets`. It serves as an isolated reference/knowledge base for enterprise memory retrieval, powering discovery of curated offerings, subject-matter experts, KX documents, and linked assets across industry verticals (financial services, healthcare, utilities, life sciences, retail, communications, energy, public sector, aerospace, chemicals, mining, high-tech) and horizontal capabilities (AI, sustainability, supply chain, cloud, cybersecurity, HR, marketing, commerce).

## `enterprise document ingestion and content extraction for ai memory / knowledge base systems`

Modules participating in the 'enterprise document ingestion and content extraction for ai memory / knowledge base systems' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/parsers`

**Capabilities (1):**

- **parsers** — Provides a pluggable document parsing subsystem that extracts text (and OCR'd image content) from a variety of file formats — PDFs, Office documents (Word, Excel, PowerPoint), HTML, raw images, and BPMN XML. It defines a common `BaseDocumentParser` interface, format-specific implementations, a `DocumentTypeDetector` for classifying files and recommending strategies, and a `DocumentParserFactory` for instantiating the correct parser per file type or named strategy. This module is consumed by `src/reinvention_ai_enterprise_memory/core/processors`, which relies on it as the foundational text-extraction layer feeding downstream document processing pipelines.

## `enterprise document ingestion and embedding for ai-powered memory/rag systems`

Modules participating in the 'enterprise document ingestion and embedding for ai-powered memory/rag systems' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/processors`

**Capabilities (1):**

- **processors** — Provides the document processing layer of the enterprise memory system, orchestrating an ETL pipeline that ingests raw document bytes, detects document types, parses and chunks content, and enriches chunks with metadata and topic-modeling signals. It also exposes a LiteLLM Proxy-backed service for generating embeddings and LLM completions with tenant isolation and batch support. It composes lower-level utilities from `core.chunkers`, `core.parsers`, and `core.topic_modelers`, and is consumed by higher layers including `core.orchestrators`, top-level `services` (notably `services.arc`), and tests.

## `enterprise document ingestion and memory/knowledge management (rag pipeline orchestration)`

Modules participating in the 'enterprise document ingestion and memory/knowledge management (rag pipeline orchestration)' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/orchestrators`

**Capabilities (1):**

- **orchestrators** — Coordinates end-to-end document ingestion pipelines for the enterprise memory system by composing storage, messaging, caching, database, and embedding adapters from `core/adapters` with text chunking from `core/chunkers` and content processors from `core/processors`. Provides both a standard `IngestionOrchestrator` (uploading files to MinIO, emitting Kafka events, caching metadata in Redis, persisting raw text to PostgreSQL, and storing embeddings in Milvus) and a `BatchIngestionOrchestrator` extension that handles concurrent batch ingestion with status tracking. Consumed by upstream `core` and `services` modules that expose ingestion capabilities to the rest of the application.

## `enterprise document memory / multi-tenant rag persistence layer`

Modules participating in the 'enterprise document memory / multi-tenant rag persistence layer' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/repositories`

**Capabilities (1):**

- **repositories** — Provides the data-access layer for the enterprise memory system, encapsulating all database operations for tenant configurations, projects, and document ingestion tracking. It composes SQLAlchemy sessions and engines from `config` with ORM entities defined in `models` to offer CRUD, schema-migration, versioning, and lifecycle-management primitives. This layer is consumed by higher-level `services`, `core/vectorstores`, `utils`, the top-level package, and `dev_setup` scripts, serving as the authoritative persistence boundary for tenant metadata, project registrations, and ingestion state.

## `enterprise knowledge/memory management — schema layer for multi-tenant document ingestion, retrieval, and project management`

Modules participating in the 'enterprise knowledge/memory management — schema layer for multi-tenant document ingestion, retrieval, and project management' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/models`

**Capabilities (1):**

- **models** — Defines the Pydantic data models and enums that form the shared schema layer of the enterprise memory system, covering document ingestion status/responses, project initialization requests/responses, retrieval queries with filter criteria and chunk results, ARC (Agentic Retrieval and Contextualization) pipeline entities and metadata, and tenant configuration. As a foundational schema module with no outbound dependencies, it is consumed broadly across the codebase by `services` (including `services/arc`), `repositories`, `utils`, the top-level `reinvention_ai_enterprise_memory` package, `dev_setup`, and `tests` to standardize request/response contracts and internal data structures.

## `enterprise knowledge/memory management — unsupervised topic modeling over document embeddings for content organization and retrieval`

Modules participating in the 'enterprise knowledge/memory management — unsupervised topic modeling over document embeddings for content organization and retrieval' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/topic_modelers`

**Capabilities (1):**

- **topic_modelers** — Provides a pluggable topic modeling subsystem for the enterprise memory core, defining a common `BaseTopicModeler` interface and multiple strategy implementations (BERTopic, LDA, KMeans, and a no-op pass-through) that fit models on document embeddings and extract topic assignments. A `TopicModelerFactory` centralizes instantiation and registration of strategies by name, enabling downstream consumers in `core/processors` to select topic modeling behavior dynamically without coupling to a specific algorithm.

## `enterprise memory / data retention infrastructure configuration`

Modules participating in the 'enterprise memory / data retention infrastructure configuration' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/config`

**Capabilities (1):**

- **config** — Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session management for tenant/project data (`database.py`) along with environment-driven purge/retention policy settings and cutoff computation (`purge_configs.py`). Consumed by `repositories`, `services`, the top-level `reinvention_ai_enterprise_memory` package, and `tests` as the foundational config layer that these consumers rely on for DB access and data-retention behavior.

## `enterprise memory data lifecycle management / scheduled maintenance jobs`

Modules participating in the 'enterprise memory data lifecycle management / scheduled maintenance jobs' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/jobs`

**Capabilities (1):**

- **jobs** — Provides standalone job runners for the enterprise memory system, currently exposing a one-time project initialization purge operation. Delegates the actual purge logic to `PurgeService` from the `services` module, acting as a thin CLI/entry-point wrapper that handles environment-based configuration and logs JSON results.

## `enterprise rag / ai knowledge-memory platform (document ingestion, vector retrieval, llm-based answering and reranking, multi-tenant project lifecycle management)`

Modules participating in the 'enterprise rag / ai knowledge-memory platform (document ingestion, vector retrieval, llm-based answering and reranking, multi-tenant project lifecycle management)' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/services`

**Capabilities (1):**

- **services** — This module is the service layer of the enterprise memory system, orchestrating end-to-end business workflows for document ingestion, retrieval, ranking, project lifecycle, and caching. It composes lower-level building blocks — vectorstore and adapter clients from `core/vectorstores` and `core/adapters`, ETL/embedding logic from `core/processors`, batch/ingestion pipelines from `core/orchestrators`, persistence via `repositories`, data shapes from `models`, and shared helpers from `utils` and `config` — into higher-level services (batch and single-document ingestion, Kafka-driven async ingestion, versioning, retrieval, LLM answering and reranking, Method-One SA selection, project initialization/rollback, TTL-based purge, and Redis result caching). It is consumed by the top-level package `src/reinvention_ai_enterprise_memory` (e.g., API routers), by scheduled `jobs`, and by `tests`.

## `event streaming / kafka messaging infrastructure`

Modules participating in the 'event streaming / kafka messaging infrastructure' domain.

**Modules in this context:**

- `event-library`

**Capabilities (1):**

- **event-library** — Packages and distributes `reinvention-ai-kafka`, a reusable Kafka producer library intended to be shared across Reinvention AI modules for publishing events to Kafka topics. This module is currently isolated in the dependency graph (no in-repo consumers or dependencies detected), suggesting it is a standalone, installable package meant to be pulled in as an external dependency by other services rather than imported directly within this repository.

## `event-driven messaging / kafka event publishing infrastructure`

Modules participating in the 'event-driven messaging / kafka event publishing infrastructure' domain.

**Modules in this context:**

- `event-library/src/event_library`

**Capabilities (1):**

- **event_library** — Provides a self-contained Kafka event publishing library that offers a high-level async `send_event` helper for emitting enriched, context-aware events. It handles JWT-based context extraction, event validation and sanitization via Pydantic models, singleton Kafka producer lifecycle management, and topic routing derived from event types. Configuration (bootstrap servers, topic prefix) is loaded from environment variables. The module is isolated in the dependency graph, meaning it is a standalone utility package intended to be imported by external services.

## `event-driven messaging / testing infrastructure`

Modules participating in the 'event-driven messaging / testing infrastructure' domain.

**Modules in this context:**

- `event-library/tests`

**Capabilities (1):**

- **tests** — Provides the unit test suite for the `event_library` module, specifically validating that `send_event` correctly delegates to the underlying Kafka event service and that `EventContext` properly manages tenant and user identifiers. This module is isolated in the dependency graph (no fan-in or fan-out), consistent with its role as a test harness rather than production code.

## `http observability / request logging for an ai enterprise memory service`

Modules participating in the 'http observability / request logging for an ai enterprise memory service' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/middleware`

**Capabilities (1):**

- **middleware** — Provides FastAPI/Starlette HTTP middleware for request/response logging and domain-specific event tracking across the enterprise memory application. Composes event emission utilities from the `utils` module to instrument general HTTP traffic as well as specialized flows for project management and Method One retrieval endpoints; consumed by the top-level `reinvention_ai_enterprise_memory` package to wire middleware into the app.

## `information retrieval / search ranking for enterprise memory`

Modules participating in the 'information retrieval / search ranking for enterprise memory' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/ranking`

**Capabilities (1):**

- **ranking** — Provides text ranking capabilities for search and retrieval within the enterprise memory system. Implements the BM25 lexical ranking algorithm for scoring document relevance to queries, and supports hybrid scoring that combines BM25 lexical scores with vector-based semantic similarity. This module appears isolated in the dependency graph, suggesting it is a self-contained ranking utility intended to be consumed by higher-level search or retrieval components.

## `infrastructure / deployment automation for enterprise memory data retention`

Modules participating in the 'infrastructure / deployment automation for enterprise memory data retention' domain.

**Modules in this context:**

- `deploy/k8s`

**Capabilities (1):**

- **k8s** — Contains Kubernetes deployment manifests for the Enterprise Memory system, currently defining a scheduled `CronJob` that runs the `purge_runner` Python module daily to enforce TTL-based data retention. This module is an isolated deployment artifact with no code-level dependencies on other modules in the graph; it references the application's `jobs.purge_runner` entry point at runtime via container invocation.

## `infrastructure / kubernetes deployment configuration for the enterprise-memory service`

Modules participating in the 'infrastructure / kubernetes deployment configuration for the enterprise-memory service' domain.

**Modules in this context:**

- `k8s`

**Capabilities (1):**

- **k8s** — Provides the Kubernetes deployment configuration for the enterprise-memory service using Kustomize. This isolated module contains a `kustomization.yaml` that references `base` resources for building customizable Kubernetes manifests, along with a README documenting external service dependencies and deployment practices.

## `kubernetes deployment configuration / devops infrastructure for development environment`

Modules participating in the 'kubernetes deployment configuration / devops infrastructure for development environment' domain.

**Modules in this context:**

- `k8s/overlays/development`

**Capabilities (1):**

- **development** — Provides a Kustomize overlay for deploying the enterprise-memory-app to the development Kubernetes environment. It composes the base manifests with environment-specific patches that reduce replica counts and adjust resource limits (via `deployment-patch.yaml`) and constrain HorizontalPodAutoscaler scaling bounds to 2–5 replicas (via `hpa-patch.yaml`). This module is isolated in the code dependency graph and is consumed by Kustomize/kubectl tooling rather than other source modules.

## `kubernetes deployment configuration / infrastructure-as-code (sandbox environment)`

Modules participating in the 'kubernetes deployment configuration / infrastructure-as-code (sandbox environment)' domain.

**Modules in this context:**

- `k8s/overlays/sandbox`

**Capabilities (1):**

- **sandbox** — Defines the Kustomize overlay for the sandbox Kubernetes environment, layering environment-specific patches on top of the base manifests to constrain the deployment to a single replica with minimal CPU/memory resources and cap autoscaling between 1 and 2 replicas, suitable for development or testing workloads. This module is isolated in the dependency graph and consumes only the shared `../../base` manifests.

## `kubernetes deployment configuration / performance environment infrastructure`

Modules participating in the 'kubernetes deployment configuration / performance environment infrastructure' domain.

**Modules in this context:**

- `k8s/overlays/performance`

**Capabilities (1):**

- **performance** — Kustomize overlay that customizes the base Kubernetes manifests for the performance environment of the `enterprise-memory-app`. It patches the Deployment to run 3 replicas with elevated CPU/memory limits, adjusts the HorizontalPodAutoscaler to scale between 3 and 10 replicas, and tunes the PodDisruptionBudget to preserve availability during voluntary disruptions. The graph indicates this module is isolated — it is consumed by `kubectl`/`kustomize` tooling rather than by other code modules.

## `kubernetes deployment configuration / test environment infrastructure for enterprise-memory-app`

Modules participating in the 'kubernetes deployment configuration / test environment infrastructure for enterprise-memory-app' domain.

**Modules in this context:**

- `k8s/overlays/test`

**Capabilities (1):**

- **test** — Defines the Kustomize overlay for the test environment of the enterprise-memory-app, composing base Kubernetes manifests with test-specific patches that set replica counts (2 replicas baseline, scaling 2-5 via HPA) and constrained CPU/memory resource requests and limits. This overlay is isolated in the module graph and consumed directly by Kustomize/kubectl tooling rather than other code modules.

## `kubernetes deployment/infrastructure manifests for an enterprise memory (rag/vector-store) service`

Modules participating in the 'kubernetes deployment/infrastructure manifests for an enterprise memory (rag/vector-store) service' domain.

**Modules in this context:**

- `k8s/base`

**Capabilities (1):**

- **base** — Provides the base Kustomize overlay of Kubernetes manifests for deploying the `enterprise-memory` application. It bundles a `Namespace`, `Deployment` (running the FastAPI app plus a `kafka-consumer-1` sidecar with OpenTelemetry auto-instrumentation), `Service`, `Ingress`, `HorizontalPodAutoscaler`, `PodDisruptionBudget`, `NetworkPolicy`, `ConfigMap` (env vars for Postgres, Milvus, MinIO, Kafka, Redis, Keycloak, OTEL, file/zip limits, etc.), `Secret` (credentials and connection strings), and a nightly TTL-purge `CronJob`, aggregated through `kustomization.yaml`. This module is isolated in the dependency graph and serves as the deployment substrate consumed by environment-specific Kustomize overlays.

## `kubernetes infrastructure / service networking for an enterprise-memory (llm memory/vector store) platform`

Modules participating in the 'kubernetes infrastructure / service networking for an enterprise-memory (llm memory/vector store) platform' domain.

**Modules in this context:**

- `k8s/base/external-services`

**Capabilities (1):**

- **external-services** — Provides Kubernetes ExternalName Service definitions that create local DNS aliases within the `enterprise-memory` namespace for infrastructure dependencies hosted in other namespaces (`litellm`, `reinvention-infra`). By declaring `litellm`, `litellm-postgresql`, `milvus`, `minio`, and `redis` as ExternalName services, this module lets workloads in `enterprise-memory` refer to these cross-namespace backends by simple local names rather than fully-qualified cluster DNS. The module is isolated in the dependency graph (no fan-in or fan-out), consistent with it being a leaf configuration layer likely composed by a higher-level kustomization.

## `kubernetes production deployment configuration / infrastructure-as-code`

Modules participating in the 'kubernetes production deployment configuration / infrastructure-as-code' domain.

**Modules in this context:**

- `k8s/overlays/production`

**Capabilities (1):**

- **production** — Defines the Kustomize production overlay that customizes the base Kubernetes manifests for production deployment. It composes patches to scale up replicas (Deployment to 4, HPA between 4–12), increase CPU/memory resource requests and limits, and enforce a PodDisruptionBudget minimum of 2 pods for high availability. This overlay is applied via `kustomization.yaml` referencing the `../../base` manifests. The module is isolated in the dependency graph and consumed directly by Kustomize/kubectl tooling at deploy time.

## `qa test configuration / test infrastructure`

Modules participating in the 'qa test configuration / test infrastructure' domain.

**Modules in this context:**

- `QATests/config`

**Capabilities (1):**

- **config** — Provides centralized test environment configuration for the QA test suite, defining paths and constants (via the `path` module) used by test cases and utilities. Consumed by `QATests/RIAI-698` test cases and `QATests/utils` helper modules to ensure consistent configuration across the QA testing infrastructure.

## `qa test fixtures / document ingestion testing for enterprise memory system`

Modules participating in the 'qa test fixtures / document ingestion testing for enterprise memory system' domain.

**Modules in this context:**

- `QATests/testData`

**Capabilities (1):**

- **testData** — Provides static test data fixtures for QA testing, including sample documents in various formats (PDF, DOCX, TXT) such as RFPs, SOPs, SOWs, and mandatory action documents. These files serve as input artifacts for validating document ingestion, processing, and handling workflows in the Enterprise Memory system's QA test suite. This module is isolated with no code dependencies — it is a pure data directory consumed by test runners.

## `qa/test automation utilities`

Modules participating in the 'qa/test automation utilities' domain.

**Modules in this context:**

- `QATests/utils`

**Capabilities (1):**

- **utils** — Provides shared test utility helpers for the QA test suite, including an API client (`apiClient.ts`) for making HTTP requests against the system under test and a file helper (`fileHelper.ts`) for file system operations such as reading/writing and cryptographic hashing via `crypto` and `fs`. Consumes configuration from `QATests/config` and is consumed by test cases like `QATests/RIAI-698` to keep test logic DRY.

## `quality assurance / api testing`

Modules participating in the 'quality assurance / api testing' domain.

**Modules in this context:**

- `QATests`

**Capabilities (1):**

- **QATests** — Houses documentation for the QATests API test suite, providing setup, execution, debugging, and troubleshooting guidance. Currently isolated in the dependency graph with no importers or dependencies, functioning as a standalone documentation module for QA engineers running API tests.

## `test/qa suite for an enterprise ai memory and document ingestion platform with authentication`

Modules participating in the 'test/qa suite for an enterprise ai memory and document ingestion platform with authentication' domain.

**Modules in this context:**

- `tests`

**Capabilities (1):**

- **tests** — Provides the pytest-based test suite for the reinvention AI enterprise memory system, covering unit tests for services (Method One selection, LiteLLM embedding, project initialization, purge, MMD context routing), integration tests for FastAPI endpoints (health checks, document ingestion, multipart file uploads, project endpoints), and authentication tests for the Keycloak-based JWT auth shim. Uses `conftest.py` to expose shared fixtures (`client`, `_stub_token_claims`) that mock authentication and database dependencies for isolated testing. Exercises code across `src/reinvention_ai_enterprise_memory` (app, services, models, utils, core processors, config) and `src/reinvention_ai_auth_shim` (jwt_validator, fastapi_adapter).

## `vector database / embedding storage and retrieval for enterprise rag memory`

Modules participating in the 'vector database / embedding storage and retrieval for enterprise rag memory' domain.

**Modules in this context:**

- `src/reinvention_ai_enterprise_memory/core/vectorstores`

**Capabilities (1):**

- **vectorstores** — Provides a pluggable vector store abstraction layer for the enterprise memory system, defining a common `VectorStoreAdapter` interface and concrete implementations for PostgreSQL (with pgvector), AWS RDS-managed PostgreSQL, and Milvus backends. Handles multi-tenant embedding storage with dynamic table/collection naming, ingestion metadata tracking, document version management (is_latest flags), and similarity/hybrid/BM25 search operations. Exposes a `VectorStoreFactory` that selects the appropriate adapter by strategy name, composing lower-level clients from `core.adapters` (e.g., Milvus), tenant/project lookups from `repositories`, and helpers from `utils` (retrieval utilities). Consumed by the top-level package and by `services` (including `services.arc`) to persist and retrieve embeddings during ingestion and RAG-style search flows.
