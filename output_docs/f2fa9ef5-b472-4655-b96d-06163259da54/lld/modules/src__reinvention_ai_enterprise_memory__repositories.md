# Module — `src/reinvention_ai_enterprise_memory/repositories` (LLD)

The `src/reinvention_ai_enterprise_memory/repositories` module serves as the authoritative persistence boundary for the enterprise memory system, encapsulating all database operations for tenant configurations, projects, and document ingestion tracking. It composes SQLAlchemy sessions and engines drawn from `src/reinvention_ai_enterprise_memory/config` with ORM entities defined in `src/reinvention_ai_enterprise_memory/models`, offering CRUD, schema-migration, versioning, and lifecycle-management primitives through three repository classes: `TenantConfigRepository`, `ProjectRepository`, and `IngestionRepository`. A fan-in of five modules indicates that this layer sits at a critical integration point—`services`, `core/vectorstores`, `utils`, the top-level package, and `dev_setup` all depend on it—while its fan-out of two keeps coupling tightly contained to configuration and model concerns.

The public surface consists of the three repository classes plus a utility function `_env_bool`, which hints at environment-driven feature toggling within the persistence layer itself. Dependents rely on this module to manage tenant metadata, project registrations, and ingestion state without directly touching SQLAlchemy sessions or raw SQL, ensuring that schema evolution and connection lifecycle remain encapsulated. The relatively high fan-in suggests that changes to repository contracts will ripple upward into multiple service and utility modules, making careful interface design essential.

For a detailed file-by-file breakdown of the four implementation units—including `tenant_config_repository.py`, `project_repository.py`, `ingestion_repository.py`, and the package `__init__.py`—consult the Codebase Guide entry for this module.

_Domain hint: `Enterprise document memory / multi-tenant RAG persistence layer`_

## Responsibility

Provides the data-access layer for the enterprise memory system, encapsulating all database operations for tenant configurations, projects, and document ingestion tracking. It composes SQLAlchemy sessions and engines from `config` with ORM entities defined in `models` to offer CRUD, schema-migration, versioning, and lifecycle-management primitives. This layer is consumed by higher-level `services`, `core/vectorstores`, `utils`, the top-level package, and `dev_setup` scripts, serving as the authoritative persistence boundary for tenant metadata, project registrations, and ingestion state.

## At a glance

| Dimension | Value |
|---|---|
| Files | 4 |
| Public surface | 4 symbol(s) |
| Collaborators | 6 |
| Fan-in | 5 module(s) |
| Fan-out | 2 module(s) |

## Public surface

- `TenantConfigRepository`
- `IngestionRepository`
- `ProjectRepository`
- `_env_bool`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`dev_setup`](./dev_setup.md)
- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/core/vectorstores`](./src__reinvention_ai_enterprise_memory__core__vectorstores.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`src/reinvention_ai_enterprise_memory/utils`](./src__reinvention_ai_enterprise_memory__utils.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/config`](./src__reinvention_ai_enterprise_memory__config.md)
- [`src/reinvention_ai_enterprise_memory/models`](./src__reinvention_ai_enterprise_memory__models.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/repositories/__init__.py` | This is a package initialization file that exposes repository classes for database operations. It… | `TenantConfigRepository`, `IngestionRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/ingestion_repository.py` | This file implements the IngestionRepository class, which manages all database operations for doc… | `IngestionRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/project_repository.py` | This file provides a repository class for managing project lifecycle operations in the em_project… | `ProjectRepository` |
| `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py` | This file implements a repository for managing tenant configuration records in the database. It h… | `TenantConfigRepository`, `_env_bool` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__repositories.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
