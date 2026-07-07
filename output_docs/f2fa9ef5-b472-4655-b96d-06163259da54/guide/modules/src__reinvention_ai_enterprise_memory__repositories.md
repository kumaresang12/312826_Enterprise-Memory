# Module — `src/reinvention_ai_enterprise_memory/repositories`

_Domain hint: `Enterprise document memory / multi-tenant RAG persistence layer`_

## Responsibility

Provides the data-access layer for the enterprise memory system, encapsulating all database operations for tenant configurations, projects, and document ingestion tracking. It composes SQLAlchemy sessions and engines from `config` with ORM entities defined in `models` to offer CRUD, schema-migration, versioning, and lifecycle-management primitives. This layer is consumed by higher-level `services`, `core/vectorstores`, `utils`, the top-level package, and `dev_setup` scripts, serving as the authoritative persistence boundary for tenant metadata, project registrations, and ingestion state.

## Public surface

- `TenantConfigRepository`
- `IngestionRepository`
- `ProjectRepository`
- `_env_bool`

## Collaborators

- `src/reinvention_ai_enterprise_memory/config`
- `src/reinvention_ai_enterprise_memory/models`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory/core/vectorstores`
- `src/reinvention_ai_enterprise_memory/utils`
- `dev_setup`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/repositories/__init__.py` | This is a package initialization file that exposes repository classes for database operations. It… | `TenantConfigRepository`, `IngestionRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py` | This file implements the IngestionRepository class, which manages all database operations for doc… | `IngestionRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/project_repository.py` | This file provides a repository class for managing project lifecycle operations in the em_project… | `ProjectRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py` | This file implements a repository for managing tenant configuration records in the database. It h… | `TenantConfigRepository`, `_env_bool` |

---

See also: [Modules index](index.md) — every module in this run.
