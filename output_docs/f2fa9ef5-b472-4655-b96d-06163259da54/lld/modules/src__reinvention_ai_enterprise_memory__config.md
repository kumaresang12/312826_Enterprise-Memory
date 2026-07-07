# Module — `src/reinvention_ai_enterprise_memory/config` (LLD)

The `src/reinvention_ai_enterprise_memory/config` module serves as the foundational configuration layer for the enterprise memory system, exporting eight public symbols that define database access and data-retention policies. It provides SQLAlchemy ORM models (`TenantConfigTable`, `ProjectsTable`) alongside session management via `get_db`, while `purge_configs.py` exposes environment-driven retention logic through `PurgeSettings`, `resolve_purge_timezone`, and `compute_project_cutoff_utc_naive`. This design centralizes environment parsing and schema definitions in a single leaf module with zero dependencies, minimizing the side-effect surface for configuration changes.

With a fan-in of four, this module sits at the base of a dependency cone that spans `repositories`, `services`, the top-level `reinvention_ai_enterprise_memory` package, and the test suite. Every consumer imports directly from `config/__init__.py`, coupling these higher layers to the ORM models and purge-cutoff computation logic defined here. The absence of outbound dependencies confirms this is a true leaf module, ensuring that changes to table schemas or retention parameters propagate upward without risking cyclic coupling.

For a file-level breakdown of `database.py` (models and session factory) and `purge_configs.py` (environment-driven cutoff logic), consult the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/config`, which enumerates all three files and their individual responsibilities.

_Domain hint: `Enterprise memory / data retention infrastructure configuration`_

## Responsibility

Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session management for tenant/project data (`database.py`) along with environment-driven purge/retention policy settings and cutoff computation (`purge_configs.py`). Consumed by `repositories`, `services`, the top-level `reinvention_ai_enterprise_memory` package, and `tests` as the foundational config layer that these consumers rely on for DB access and data-retention behavior.

## At a glance

| Dimension | Value |
|---|---|
| Files | 3 |
| Public surface | 8 symbol(s) |
| Collaborators | 4 |
| Fan-in | 4 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `get_table_name`
- `TenantConfigTable`
- `ProjectsTable`
- `get_db`
- `PurgeSettings`
- `resolve_purge_timezone`
- `compute_project_cutoff_utc_naive`
- `env_bool`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`src/reinvention_ai_enterprise_memory/repositories`](./src__reinvention_ai_enterprise_memory__repositories.md)
- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)
- [`tests`](./tests.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/config/__init__.py` | This is the configuration package initialization file that aggregates and exports configuration m… | `database`, `purge_configs` |
| `src/reinvention_ai_enterprise_memory/config/database.py` | Provides database configuration and ORM models for the enterprise memory system. Defines table na… | `get_table_name`, `TenantConfigTable`, `ProjectsTable`, … (+1) |
| `src/reinvention_ai_enterprise_memory/config/purge_configs.py` | This file provides configuration management for purge jobs, including reading purge settings from… | `PurgeSettings`, `resolve_purge_timezone`, `compute_project_cutoff_utc_naive`, … (+1) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__config.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
