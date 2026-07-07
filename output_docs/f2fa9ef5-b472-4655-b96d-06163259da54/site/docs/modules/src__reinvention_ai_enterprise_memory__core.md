# Module — `src/reinvention_ai_enterprise_memory/core`

_Domain hint: `Enterprise AI memory / knowledge management platform`_

## Responsibility

Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primary subsystems (`adapters`, `orchestrators`, `processors`) into a unified namespace, and providing an authentication integration layer that wires in `reinvention_ai_auth_shim` for API auth. It is consumed by the top-level `reinvention_ai_enterprise_memory` package and `tests`, and composes functionality from its internal `adapters`, `orchestrators`, and `processors` submodules together with the external `reinvention_ai_auth_shim`.

## Public surface

- `adapters`
- `orchestrators`
- `processors`

## Collaborators

- `src/reinvention_ai_auth_shim`
- `src/reinvention_ai_enterprise_memory/core/adapters`
- `src/reinvention_ai_enterprise_memory/core/orchestrators`
- `src/reinvention_ai_enterprise_memory/core/processors`
- `src/reinvention_ai_enterprise_memory`
- `tests`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/__init__.py` | This file serves as the core module's public interface, re-exporting key components from submodul… | `adapters`, `orchestrators`, `processors` |
| `src/reinvention_ai_enterprise_memory/core/auth.py` | This file serves as an authentication module for the enterprise memory service. It imports authen… | — |

---

See also: [Modules index](index.md) — every module in this run.
