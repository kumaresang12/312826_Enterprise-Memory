# Module — `src/reinvention_ai_enterprise_memory/jobs`

_Domain hint: `Enterprise memory data lifecycle management / scheduled maintenance jobs`_

## Responsibility

Provides standalone job runners for the enterprise memory system, currently exposing a one-time project initialization purge operation. Delegates the actual purge logic to `PurgeService` from the `services` module, acting as a thin CLI/entry-point wrapper that handles environment-based configuration and logs JSON results.

## Public surface

- `main`
- `purge_runner`

## Collaborators

- `src/reinvention_ai_enterprise_memory/services`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/jobs/__init__.py` | This is an initialization file for the jobs package that imports and exposes the purge_runner mod… | `purge_runner` |
| `src/reinvention_ai_enterprise_memory/jobs/purge_runner.py` | This file provides a standalone job runner that executes a one-time project initialization purge… | `main` |

---

See also: [Modules index](index.md) — every module in this run.
