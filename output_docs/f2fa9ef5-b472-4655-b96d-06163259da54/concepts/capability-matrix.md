# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Capability matrix

One row per capability, with its bounded context, the modules that implement it, and the routes it exposes (when an HTTP surface is involved). Routes deep-link into the per-route reference page so readers can pivot from the domain view to the technical contract.

## `authentication and authorization (oidc/jwt shim for enterprise ai memory services)`

| Capability | Modules | Routes |
|---|---|---|
| **reinvention_ai_auth_shim** | `src/reinvention_ai_auth_shim` | — |


## `ci/cd automation for the enterprise-memory service`

| Capability | Modules | Routes |
|---|---|---|
| **workflows** | `.github/workflows` | — |


## `data ingestion qa / integration testing`

| Capability | Modules | Routes |
|---|---|---|
| **RIAI-698** | `QATests/RIAI-698` | — |


## `deployment / infrastructure configuration for an enterprise memory service`

| Capability | Modules | Routes |
|---|---|---|
| **deploy** | `deploy` | — |


## `developer documentation / authentication (keycloak, jwt, rbac)`

| Capability | Modules | Routes |
|---|---|---|
| **Houses developer-facing documentation for the project** | `docs` | — |


## `devops/tenant provisioning for a multi-tenant enterprise memory/rag system`

| Capability | Modules | Routes |
|---|---|---|
| **dev_setup** | `dev_setup` | — |


## `document ingestion messaging infrastructure (kafka topic provisioning)`

| Capability | Modules | Routes |
|---|---|---|
| **kafka-topic** | `k8s/base/kafka-topic` | — |


## `document preprocessing / text segmentation for rag and enterprise memory pipelines`

| Capability | Modules | Routes |
|---|---|---|
| **chunkers** | `src/reinvention_ai_enterprise_memory/core/chunkers` | — |


## `enterprise ai knowledge/memory platform — multi-tenant document ingestion and retrieval-augmented generation (rag)`

| Capability | Modules | Routes |
|---|---|---|
| **Top-level package for the Reinvention AI Enterprise Memory service** | `src/reinvention_ai_enterprise_memory` | `GET /`, `GET /metrics/cache`, `GET /v1/ingestions/{ingestion_id}`, `POST /metrics/cache/reset`, `POST /v1/ingestions`, `POST /v1/projects/init`, `POST /v1/retrieval` |


## `enterprise ai memory / knowledge management platform`

| Capability | Modules | Routes |
|---|---|---|
| **core** | `src/reinvention_ai_enterprise_memory/core` | — |


## `enterprise ai memory / rag infrastructure integration layer`

| Capability | Modules | Routes |
|---|---|---|
| **adapters** | `src/reinvention_ai_enterprise_memory/core/adapters` | — |


## `enterprise ai memory / rag platform — shared infrastructure utilities (validation, observability, caching, ingestion, retrieval helpers) for a multi-tenant document ingestion and retrieval system`

| Capability | Modules | Routes |
|---|---|---|
| **utils** | `src/reinvention_ai_enterprise_memory/utils` | — |


## `enterprise ai memory / retrieval-augmented generation (rag) with entity-aware context enrichment`

| Capability | Modules | Routes |
|---|---|---|
| **arc** | `src/reinvention_ai_enterprise_memory/services/arc` | — |


## `enterprise ai memory / retrieval-augmented generation infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **.** | `.` | — |


## `enterprise consulting / delivery methodology knowledge base (method one plan templates for transformation, migration, managed services, and implementation engagements)`

| Capability | Modules | Routes |
|---|---|---|
| **method_one_plans** | `src/reinvention_ai_enterprise_memory/data/method_one_plans` | — |


## `enterprise consulting asset catalog (accenture/aws reinvention) — industry solutions, accelerators, and diagnostics across cross-industry business domains`

| Capability | Modules | Routes |
|---|---|---|
| **assets** | `src/reinvention_ai_enterprise_memory/data/arc/assets` | — |


## `enterprise consulting delivery methodologies / knowledge base for ai-powered enterprise memory`

| Capability | Modules | Routes |
|---|---|---|
| **method_one_summaries** | `src/reinvention_ai_enterprise_memory/data/method_one_summaries` | — |


## `enterprise consulting knowledge management — accenture reinvention console asset-led journey companion catalog spanning industry and cross-industry transformation offerings`

| Capability | Modules | Routes |
|---|---|---|
| **companions** | `src/reinvention_ai_enterprise_memory/data/arc/companions` | — |


## `enterprise document ingestion and content extraction for ai memory / knowledge base systems`

| Capability | Modules | Routes |
|---|---|---|
| **parsers** | `src/reinvention_ai_enterprise_memory/core/parsers` | — |


## `enterprise document ingestion and embedding for ai-powered memory/rag systems`

| Capability | Modules | Routes |
|---|---|---|
| **processors** | `src/reinvention_ai_enterprise_memory/core/processors` | — |


## `enterprise document ingestion and memory/knowledge management (rag pipeline orchestration)`

| Capability | Modules | Routes |
|---|---|---|
| **orchestrators** | `src/reinvention_ai_enterprise_memory/core/orchestrators` | — |


## `enterprise document memory / multi-tenant rag persistence layer`

| Capability | Modules | Routes |
|---|---|---|
| **repositories** | `src/reinvention_ai_enterprise_memory/repositories` | — |


## `enterprise knowledge/memory management — schema layer for multi-tenant document ingestion, retrieval, and project management`

| Capability | Modules | Routes |
|---|---|---|
| **models** | `src/reinvention_ai_enterprise_memory/models` | — |


## `enterprise knowledge/memory management — unsupervised topic modeling over document embeddings for content organization and retrieval`

| Capability | Modules | Routes |
|---|---|---|
| **topic_modelers** | `src/reinvention_ai_enterprise_memory/core/topic_modelers` | — |


## `enterprise memory / data retention infrastructure configuration`

| Capability | Modules | Routes |
|---|---|---|
| **config** | `src/reinvention_ai_enterprise_memory/config` | — |


## `enterprise memory data lifecycle management / scheduled maintenance jobs`

| Capability | Modules | Routes |
|---|---|---|
| **jobs** | `src/reinvention_ai_enterprise_memory/jobs` | — |


## `enterprise rag / ai knowledge-memory platform (document ingestion, vector retrieval, llm-based answering and reranking, multi-tenant project lifecycle management)`

| Capability | Modules | Routes |
|---|---|---|
| **services** | `src/reinvention_ai_enterprise_memory/services` | — |


## `event streaming / kafka messaging infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **event-library** | `event-library` | — |


## `event-driven messaging / kafka event publishing infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **event_library** | `event-library/src/event_library` | — |


## `event-driven messaging / testing infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **tests** | `event-library/tests` | — |


## `http observability / request logging for an ai enterprise memory service`

| Capability | Modules | Routes |
|---|---|---|
| **middleware** | `src/reinvention_ai_enterprise_memory/middleware` | — |


## `information retrieval / search ranking for enterprise memory`

| Capability | Modules | Routes |
|---|---|---|
| **ranking** | `src/reinvention_ai_enterprise_memory/core/ranking` | — |


## `infrastructure / deployment automation for enterprise memory data retention`

| Capability | Modules | Routes |
|---|---|---|
| **k8s** | `deploy/k8s` | — |


## `infrastructure / kubernetes deployment configuration for the enterprise-memory service`

| Capability | Modules | Routes |
|---|---|---|
| **k8s** | `k8s` | — |


## `kubernetes deployment configuration / devops infrastructure for development environment`

| Capability | Modules | Routes |
|---|---|---|
| **development** | `k8s/overlays/development` | — |


## `kubernetes deployment configuration / infrastructure-as-code (sandbox environment)`

| Capability | Modules | Routes |
|---|---|---|
| **sandbox** | `k8s/overlays/sandbox` | — |


## `kubernetes deployment configuration / performance environment infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **performance** | `k8s/overlays/performance` | — |


## `kubernetes deployment configuration / test environment infrastructure for enterprise-memory-app`

| Capability | Modules | Routes |
|---|---|---|
| **test** | `k8s/overlays/test` | — |


## `kubernetes deployment/infrastructure manifests for an enterprise memory (rag/vector-store) service`

| Capability | Modules | Routes |
|---|---|---|
| **base** | `k8s/base` | — |


## `kubernetes infrastructure / service networking for an enterprise-memory (llm memory/vector store) platform`

| Capability | Modules | Routes |
|---|---|---|
| **external-services** | `k8s/base/external-services` | — |


## `kubernetes production deployment configuration / infrastructure-as-code`

| Capability | Modules | Routes |
|---|---|---|
| **production** | `k8s/overlays/production` | — |


## `qa test configuration / test infrastructure`

| Capability | Modules | Routes |
|---|---|---|
| **config** | `QATests/config` | — |


## `qa test fixtures / document ingestion testing for enterprise memory system`

| Capability | Modules | Routes |
|---|---|---|
| **testData** | `QATests/testData` | — |


## `qa/test automation utilities`

| Capability | Modules | Routes |
|---|---|---|
| **utils** | `QATests/utils` | — |


## `quality assurance / api testing`

| Capability | Modules | Routes |
|---|---|---|
| **QATests** | `QATests` | — |


## `test/qa suite for an enterprise ai memory and document ingestion platform with authentication`

| Capability | Modules | Routes |
|---|---|---|
| **tests** | `tests` | — |


## `vector database / embedding storage and retrieval for enterprise rag memory`

| Capability | Modules | Routes |
|---|---|---|
| **vectorstores** | `src/reinvention_ai_enterprise_memory/core/vectorstores` | — |

