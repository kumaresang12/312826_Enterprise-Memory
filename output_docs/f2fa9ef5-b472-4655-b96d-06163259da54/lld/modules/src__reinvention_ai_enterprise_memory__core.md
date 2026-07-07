# Module — `src/reinvention_ai_enterprise_memory/core` (LLD)

The `src/reinvention_ai_enterprise_memory/core` module acts as the aggregation layer for the enterprise memory system, pulling together three internal subsystems—`adapters`, `orchestrators`, and `processors`—and binding them with an external authentication shim. Its public surface consists solely of those three re-exported namespaces, making it a composition root that simplifies the import story for consumers: the top-level `reinvention_ai_enterprise_memory` package and `tests` both depend on `core` to access the unified API. This design centralizes coupling in one place, preventing each downstream consumer from independently wiring adapters, orchestrators, and processors.

Fan-out is four—the three internal subsystems plus `reinvention_ai_auth_shim`—while fan-in is two, reflecting that only the parent package and the test suite rely on `core`. The module itself contains just two files: `__init__.py` handles re-exports, and `auth.py` wires `reinvention_ai_auth_shim` into the authentication surface. This minimal footprint signals that `core` exists primarily to establish namespace boundaries and provide the auth integration point, not to host business logic.

For the file-level breakdown of `__init__.py` and `auth.py`, see the Codebase Guide entry for this module.

_Domain hint: `Enterprise AI memory / knowledge management platform`_

## Responsibility

Serves as the central core package of the enterprise memory system, aggregating and re-exporting the primary subsystems (`adapters`, `orchestrators`, `processors`) into a unified namespace, and providing an authentication integration layer that wires in `reinvention_ai_auth_shim` for API auth. It is consumed by the top-level `reinvention_ai_enterprise_memory` package and `tests`, and composes functionality from its internal `adapters`, `orchestrators`, and `processors` submodules together with the external `reinvention_ai_auth_shim`.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 3 symbol(s) |
| Collaborators | 6 |
| Fan-in | 2 module(s) |
| Fan-out | 4 module(s) |

## Public surface

- `adapters`
- `orchestrators`
- `processors`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory`](./src__reinvention_ai_enterprise_memory.md)
- [`tests`](./tests.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`src/reinvention_ai_auth_shim`](./src__reinvention_ai_auth_shim.md)
- [`src/reinvention_ai_enterprise_memory/core/adapters`](./src__reinvention_ai_enterprise_memory__core__adapters.md)
- [`src/reinvention_ai_enterprise_memory/core/orchestrators`](./src__reinvention_ai_enterprise_memory__core__orchestrators.md)
- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/__init__.py` | This file serves as the core module's public interface, re-exporting key components from submodul… | `adapters`, `orchestrators`, `processors` |
| `src/reinvention_ai_enterprise_memory/core/auth.py` | This file serves as an authentication module for the enterprise memory service. It imports authen… | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
