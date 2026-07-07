# Module — `dev_setup` (LLD)

The `dev_setup` module serves as the operational bootstrap layer for the multi-tenant Enterprise Memory system, exposing a five-symbol public surface (`create_tenant`, `LiteLLMTeam`, `get_auth_token`, `ingest_file`, `main`) that orchestrates tenant provisioning workflows and ingestion smoke tests. With zero fan-in and fan-out of two, this is effectively a leaf module in execution topology—nothing inside the system depends on it—but it acts as a *composition root* for setup tasks, reaching down into `src/reinvention_ai_enterprise_memory/repositories` and `src/reinvention_ai_enterprise_memory/models` to persist tenant records, team mappings, and API credentials. The core workflow chains LiteLLM team creation, token generation via `get_auth_token`, and persistence of tenant entities through repository adapters, while `ingest_method_one_test.py` exercises the ingestion endpoint to validate end-to-end plumbing.

Because this module carries runtime configuration artifacts (`litellm.yaml`, `openapi.yaml`) alongside imperative scripts, it straddles DevOps and developer experience concerns—files here define the proxy's model registry and document the deployed API contract. The coupling to repositories and models is narrow and write-only; `dev_setup` seeds state but never queries it, keeping the dependency graph acyclic. For engineers onboarding to the provisioning flow or debugging tenant setup failures, the five exported functions in `create_tenant.py` and `litellm_team.py` form the natural entry points.

The **Codebase Guide** entry for `dev_setup` enumerates all five files inside this directory and their individual purposes, including the YAML configuration surfaces that underpin proxy and API documentation.

_Domain hint: `DevOps/tenant provisioning for a multi-tenant enterprise memory/RAG system`_

## Responsibility

Development and setup utilities for provisioning and testing the Enterprise Memory ETL system. Handles tenant creation workflows (LiteLLM team setup, API key generation, tenant configuration persistence via `src/reinvention_ai_enterprise_memory/repositories` and `src/reinvention_ai_enterprise_memory/models`), provides test scripts for ingestion endpoints, and contains runtime configuration artifacts (LiteLLM proxy YAML, OpenAPI specification) that document and configure the deployed system.

## At a glance

| Dimension | Value |
|---|---|
| Files | 5 |
| Public surface | 5 symbol(s) |
| Collaborators | 2 |
| Fan-in | 0 module(s) |
| Fan-out | 2 module(s) |

## Public surface

- `create_tenant`
- `LiteLLMTeam`
- `get_auth_token`
- `ingest_file`
- `main`

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `dev_setup/create_tenant.py` | This file provides functionality to create and configure new tenants in the system, including set… | `create_tenant`, `main` |
| `dev_setup/ingest_method_one_test.py` | This file provides a test script for ingesting SA (Static Analysis) summary files using Method On… | `get_auth_token`, `ingest_file`, `main` |
| `dev_setup/litellm.yaml` | Configures the LiteLLM proxy server with database connection, port settings, and model definition… | — |
| `dev_setup/litellm_team.py` | Provides a service class for managing LiteLLM teams to enable tenant isolation, including operati… | `LiteLLMTeam` |
| `dev_setup/openapi.yaml` | Defines the OpenAPI specification for the Enterprise Memory ETL System API, documenting endpoints… | `/health`, `/documents`, `/documents/{id}`, … (+2) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/dev_setup.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
