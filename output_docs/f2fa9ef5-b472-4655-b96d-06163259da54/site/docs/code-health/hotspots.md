# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Coupling hotspots

Modules ranked by **fan-in × fan-out** — the modules that both depend on a lot AND are depended on by a lot. Touching one of these is touching the seams between many subsystems.

| Score | Module | Fan-in (depended on by) | Fan-out (depends on) |
|---|---|---|---|
| 24 | `src/reinvention_ai_enterprise_memory/services` | 3 | 8 |
| 18 | `src/reinvention_ai_enterprise_memory/core/processors` | 6 | 3 |
| 14 | `src/reinvention_ai_enterprise_memory/utils` | 7 | 2 |
| 12 | `src/reinvention_ai_enterprise_memory` | 1 | 12 |
| 10 | `src/reinvention_ai_enterprise_memory/repositories` | 5 | 2 |
| 9 | `src/reinvention_ai_enterprise_memory/core/vectorstores` | 3 | 3 |
| 8 | `src/reinvention_ai_enterprise_memory/core` | 2 | 4 |
| 6 | `src/reinvention_ai_enterprise_memory/core/orchestrators` | 2 | 3 |
| 5 | `src/reinvention_ai_enterprise_memory/services/arc` | 1 | 5 |
| 3 | `src/reinvention_ai_auth_shim` | 3 | 1 |

_Score = fan-in × fan-out. A module with `(in=5, out=5)` is a worse hotspot (score 25) than one with `(in=10, out=1)` or `(in=1, out=10)` (score 10). Pure libraries (high fan-in, low fan-out) and pure orchestrators (low fan-in, high fan-out) sit at the bottom — they're expected to have asymmetric edges._
