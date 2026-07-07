# code-analyser-repo-dtzxi3xl — Architecture

The system is a **layered modular monolith** with a strict acyclic 7-layer stratification that enforces vertical dependency flow from the FastAPI application layer down through orchestration, services, repositories, and processors to a shared-kernel base of `models`, `adapters`, and `config`. This architectural choice trades the operational complexity of service boundaries for compile-time coupling discipline: zero import cycles across 47 modules and 58 edges mean layering violations are caught at import time, not runtime. The `models` and `utils` modules emerge as the most depended-on artifacts (each with 7 incoming edges), anchoring the system's vocabulary and utility surface, while `core/adapters` and `core/processors` form the composition seam where external integrations and domain logic attach to the shared kernel. The `repositories` module sits one layer above, mediating persistence concerns without leaking storage details upward.

FastAPI serves as the sole web framework, positioning the top-layer `app` module as the system's composition root where HTTP routes, middleware, and the auth shim converge. Services and orchestrators occupy the middle layers, fanning out to the repository and processor interfaces below; this fan-in pattern toward `models` and fan-out from `services` reflects a classical hexagonal arrangement within the monolith's layered envelope. The absence of cycles and the clean separation between `services` and `services/arc` suggest intentional namespace partitioning, likely isolating agent runtime capabilities from stateless request handlers. The **Codebase Guide** materializes this layering in directory structure; **Configuration** enumerates the environment contract; **Operations** covers the FastAPI deployment surface.

**Architecture style.** layered modular monolith with a shared-kernel core (acyclic 7-layer stratification: models/adapters/config at the base, repositories and processors above, orchestrators and utils next, then vectorstores/middleware/auth-shim, then services and services/arc, then the FastAPI app and jobs, with tests on top)

## System diagram

Modules (23 of 46 shown) connected by 58 of 58 aggregated import edge(s). Most depended-on: `src/reinvention_ai_enterprise_memory/models` (7), `src/reinvention_ai_enterprise_memory/utils` (7), `src/reinvention_ai_enterprise_memory/core/adapters` (6). Most depending: `src/reinvention_ai_enterprise_memory` (12), `src/reinvention_ai_enterprise_memory/services` (8), `tests` (8). The graph stratifies into 7 topological layer(s). The dependency graph is acyclic.

```mermaid
graph LR
  QATests_RIAI_698["QATests/RIAI-698"]
  QATests_config["QATests/config"]
  QATests_utils["QATests/utils"]
  dev_setup["dev_setup"]
  src_reinvention_ai_auth_shim["src/reinvention_ai_auth_shim"]
  src_reinvention_ai_enterprise_memory["src/reinvention_ai_enterprise_memory"]
  src_reinvention_ai_enterprise_memory_config["src/reinvention_ai_enterprise_memory/config"]
  src_reinvention_ai_enterprise_memory_core["src/reinvention_ai_enterprise_memory/core"]
  src_reinvention_ai_enterprise_memory_core_adapters["src/reinvention_ai_enterprise_memory/core/adapters"]
  src_reinvention_ai_enterprise_memory_core_chunkers["src/reinvention_ai_enterprise_memory/core/chunkers"]
  src_reinvention_ai_enterprise_memory_core_orchestrators["src/reinvention_ai_enterprise_memory/core/orchestrators"]
  src_reinvention_ai_enterprise_memory_core_parsers["src/reinvention_ai_enterprise_memory/core/parsers"]
  src_reinvention_ai_enterprise_memory_core_processors["src/reinvention_ai_enterprise_memory/core/processors"]
  src_reinvention_ai_enterprise_memory_core_topic_modelers["src/reinvention_ai_enterprise_memory/core/topic_modelers"]
  src_reinvention_ai_enterprise_memory_core_vectorstores["src/reinvention_ai_enterprise_memory/core/vectorstores"]
  src_reinvention_ai_enterprise_memory_jobs["src/reinvention_ai_enterprise_memory/jobs"]
  src_reinvention_ai_enterprise_memory_middleware["src/reinvention_ai_enterprise_memory/middleware"]
  src_reinvention_ai_enterprise_memory_models["src/reinvention_ai_enterprise_memory/models"]
  src_reinvention_ai_enterprise_memory_repositories["src/reinvention_ai_enterprise_memory/repositories"]
  src_reinvention_ai_enterprise_memory_services["src/reinvention_ai_enterprise_memory/services"]
  src_reinvention_ai_enterprise_memory_services_arc["src/reinvention_ai_enterprise_memory/services/arc"]
  src_reinvention_ai_enterprise_memory_utils["src/reinvention_ai_enterprise_memory/utils"]
  tests["tests"]
  QATests_RIAI_698 -->|15| QATests_config
  src_reinvention_ai_enterprise_memory_services -->|7| src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services -->|7| src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory_services -->|6| src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_services -->|5| src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_services -->|4| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_services_arc -->|4| src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_repositories -->|3| src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory_services -->|3| src_reinvention_ai_enterprise_memory_core_vectorstores
  tests -->|3| src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory_core_orchestrators -->|2| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_core_vectorstores -->|2| src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_repositories -->|2| src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services -->|2| src_reinvention_ai_enterprise_memory_core_orchestrators
  src_reinvention_ai_enterprise_memory_utils -->|2| src_reinvention_ai_enterprise_memory_models
  tests -->|2| src_reinvention_ai_enterprise_memory
  tests -->|2| src_reinvention_ai_enterprise_memory_config
  tests -->|2| src_reinvention_ai_enterprise_memory_models
  tests -->|2| src_reinvention_ai_enterprise_memory_utils
  QATests_RIAI_698 --> QATests_utils
  QATests_utils --> QATests_config
  dev_setup --> src_reinvention_ai_enterprise_memory_models
  dev_setup --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_auth_shim --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_auth_shim
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_core_vectorstores
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_middleware
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_services_arc
  src_reinvention_ai_enterprise_memory --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_auth_shim
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_orchestrators
  src_reinvention_ai_enterprise_memory_core --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_core_orchestrators --> src_reinvention_ai_enterprise_memory_core_chunkers
  src_reinvention_ai_enterprise_memory_core_orchestrators --> src_reinvention_ai_enterprise_memory_core_processors
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_chunkers
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_parsers
  src_reinvention_ai_enterprise_memory_core_processors --> src_reinvention_ai_enterprise_memory_core_topic_modelers
  src_reinvention_ai_enterprise_memory_core_vectorstores --> src_reinvention_ai_enterprise_memory_repositories
  src_reinvention_ai_enterprise_memory_core_vectorstores --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_jobs --> src_reinvention_ai_enterprise_memory_services
  src_reinvention_ai_enterprise_memory_middleware --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_services --> src_reinvention_ai_enterprise_memory_config
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_core_adapters
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_core_vectorstores
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_models
  src_reinvention_ai_enterprise_memory_services_arc --> src_reinvention_ai_enterprise_memory_utils
  src_reinvention_ai_enterprise_memory_utils --> src_reinvention_ai_enterprise_memory_repositories
  tests --> src_reinvention_ai_auth_shim
  tests --> src_reinvention_ai_enterprise_memory_core
  tests --> src_reinvention_ai_enterprise_memory_core_processors
```

## Layers

_Topological layers, leaves first. Modules in layer 0 depend on nothing internal; deeper layers depend on shallower ones. Cyclic SCCs collapse to a single layer._

- **Layer 0** (30 module(s)): `.github/workflows`, `QATests`, `QATests/config`, `QATests/testData`, `deploy`, `deploy/k8s`, `docs`, `event-library` _(and 22 more)_
- **Layer 1** (3 module(s)): `QATests/utils`, `src/reinvention_ai_enterprise_memory/core/processors`, `src/reinvention_ai_enterprise_memory/repositories`
- **Layer 2** (4 module(s)): `QATests/RIAI-698`, `dev_setup`, `src/reinvention_ai_enterprise_memory/core/orchestrators`, `src/reinvention_ai_enterprise_memory/utils`
- **Layer 3** (3 module(s)): `src/reinvention_ai_auth_shim`, `src/reinvention_ai_enterprise_memory/core/vectorstores`, `src/reinvention_ai_enterprise_memory/middleware`
- **Layer 4** (3 module(s)): `src/reinvention_ai_enterprise_memory/core`, `src/reinvention_ai_enterprise_memory/services`, `src/reinvention_ai_enterprise_memory/services/arc`
- **Layer 5** (2 module(s)): `src/reinvention_ai_enterprise_memory`, `src/reinvention_ai_enterprise_memory/jobs`
- **Layer 6** (1 module(s)): `tests`


---

**Related surfaces.** [Components](components.md) · [Overview / architecture-diagram](../overview/architecture-diagram.md)
