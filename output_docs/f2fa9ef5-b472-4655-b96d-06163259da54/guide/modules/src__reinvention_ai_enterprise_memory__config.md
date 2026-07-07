# Module — `src/reinvention_ai_enterprise_memory/config`

_Domain hint: `Enterprise memory / data retention infrastructure configuration`_

## Responsibility

Centralizes configuration for the enterprise memory system, providing SQLAlchemy ORM models and session management for tenant/project data (`database.py`) along with environment-driven purge/retention policy settings and cutoff computation (`purge_configs.py`). Consumed by `repositories`, `services`, the top-level `reinvention_ai_enterprise_memory` package, and `tests` as the foundational config layer that these consumers rely on for DB access and data-retention behavior.

## Public surface

- `get_table_name`
- `TenantConfigTable`
- `ProjectsTable`
- `get_db`
- `PurgeSettings`
- `resolve_purge_timezone`
- `compute_project_cutoff_utc_naive`
- `env_bool`

## Collaborators

- `src/reinvention_ai_enterprise_memory/repositories`
- `src/reinvention_ai_enterprise_memory/services`
- `src/reinvention_ai_enterprise_memory`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/config/__init__.py` | This is the configuration package initialization file that aggregates and exports configuration m… | `database`, `purge_configs` |
| `src/reinvention_ai_enterprise_memory/config/database.py` | Provides database configuration and ORM models for the enterprise memory system. Defines table na… | `get_table_name`, `TenantConfigTable`, `ProjectsTable`, … (+1) |
| `src/reinvention_ai_enterprise_memory/config/purge_configs.py` | This file provides configuration management for purge jobs, including reading purge settings from… | `PurgeSettings`, `resolve_purge_timezone`, `compute_project_cutoff_utc_naive`, … (+1) |

---

See also: [Modules index](index.md) — every module in this run.
