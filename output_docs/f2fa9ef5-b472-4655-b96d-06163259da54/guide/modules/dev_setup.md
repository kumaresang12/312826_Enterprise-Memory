# Module — `dev_setup`

_Domain hint: `DevOps/tenant provisioning for a multi-tenant enterprise memory/RAG system`_

## Responsibility

Development and setup utilities for provisioning and testing the Enterprise Memory ETL system. Handles tenant creation workflows (LiteLLM team setup, API key generation, tenant configuration persistence via `src/reinvention_ai_enterprise_memory/repositories` and `src/reinvention_ai_enterprise_memory/models`), provides test scripts for ingestion endpoints, and contains runtime configuration artifacts (LiteLLM proxy YAML, OpenAPI specification) that document and configure the deployed system.

## Public surface

- `create_tenant`
- `LiteLLMTeam`
- `get_auth_token`
- `ingest_file`
- `main`

## Collaborators

- `src/reinvention_ai_enterprise_memory/models`
- `src/reinvention_ai_enterprise_memory/repositories`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `dev_setup/create_tenant.py` | This file provides functionality to create and configure new tenants in the system, including set… | `create_tenant`, `main` |
| `dev_setup/ingest_method_one_test.py` | This file provides a test script for ingesting SA (Static Analysis) summary files using Method On… | `get_auth_token`, `ingest_file`, `main` |
| `dev_setup/litellm.yaml` | Configures the LiteLLM proxy server with database connection, port settings, and model definition… | — |
| `dev_setup/litellm_team.py` | Provides a service class for managing LiteLLM teams to enable tenant isolation, including operati… | `LiteLLMTeam` |
| `dev_setup/openapi.yaml` | Defines the OpenAPI specification for the Enterprise Memory ETL System API, documenting endpoints… | `/health`, `/documents`, `/documents/{id}`, … (+2) |

---

See also: [Modules index](index.md) — every module in this run.
