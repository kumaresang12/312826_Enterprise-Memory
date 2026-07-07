# Module — `src/reinvention_ai_enterprise_memory/jobs` (LLD)

The `src/reinvention_ai_enterprise_memory/jobs` module serves as the CLI entry-point layer for scheduled maintenance operations, currently exposing `main` and `purge_runner` in its public surface. It delegates all business logic to `PurgeService` from `services`, acting as a thin adapter that reads environment-based configuration and formats JSON output for external orchestration. With zero fan-in, this is a leaf module in the call graph—no other module imports it—making it a natural home for standalone executables invoked by cron or container entrypoints rather than application code.

The single outbound dependency on `src/reinvention_ai_enterprise_memory/services` keeps coupling minimal: `jobs` supplies the invocation context (project ID, environment variables) while `services` carries the purge logic and database interaction. This separation ensures that the one-time project initialization purge can be triggered independently without dragging in the full application surface. Because `jobs` has no dependents, changes here ripple nowhere else in the system, though its reliance on `services` means that any breaking change to `PurgeService` will require corresponding updates to the runner wrappers.

For the two files that implement this responsibility and the environment-configuration details that govern how the purge job reads credentials and project settings, consult the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/jobs`.

_Domain hint: `Enterprise memory data lifecycle management / scheduled maintenance jobs`_

## Responsibility

Provides standalone job runners for the enterprise memory system, currently exposing a one-time project initialization purge operation. Delegates the actual purge logic to `PurgeService` from the `services` module, acting as a thin CLI/entry-point wrapper that handles environment-based configuration and logs JSON results.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 2 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 1 module(s) |

## Public surface

- `main`
- `purge_runner`

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_enterprise_memory/services`](./src__reinvention_ai_enterprise_memory__services.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/jobs/__init__.py` | This is an initialization file for the jobs package that imports and exposes the purge_runner mod… | `purge_runner` |
| `src/reinvention_ai_enterprise_memory/jobs/purge_runner.py` | This file provides a standalone job runner that executes a one-time project initialization purge… | `main` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__jobs.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
