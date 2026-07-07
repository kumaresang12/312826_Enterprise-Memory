# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Quality and coverage

<!-- alpha8-narrative:overview -->
## Overview

This page reports how thoroughly the documentation pipeline analyzed the codebase. The system processed 1,972 files and captured 47 modules, 7 routes with full detail, and 32 distinct entities such as classes or major configuration objects. It also generated 2,776 embeddings to enable semantic search across the codebase, giving you multiple entry points into the technical landscape.

The pipeline flagged this run as degraded because at least one summary was produced from a mocked LLM response rather than a live model call. This typically happens when rate limits are hit or network issues interrupt analysis. The affected summaries may lack detail or context that a full pass would provide, though the structural data—routes, modules, entities—remains accurate.

Use the tables below to identify which files and components were captured, and cross-reference coverage gaps against your team's priorities. If critical paths or modules appear under-documented, consider re-running the analysis or filing an issue to extend the pipeline's reach.
<!-- /alpha8-narrative:overview -->
This page measures how well the codebase **explains itself** to future readers. The signals are derived from facts the upstream agents already extract — no extra LLM calls — so they're stable across re-runs and citation-friendly.

## Documentation coverage

| Signal | Documented | Total | Coverage |
|---|---|---|---|
| Public functions / classes with a docstring | 639 | 823 | 78% |
| HTTP routes with a handler docstring | 7 | 7 | 100% |
| Entity fields with a description | 0 | 326 | 0% |
| Modules with a README | 4 | 46 | 9% |
| Public symbols referenced from a test file | 92 | 535 | 17% |

### Detection notes

Docstring detection currently runs only against languages whose doc-comment lives **inside** the declaration body (Python `"""..."""`). For languages that put the doc-comment **before** the declaration (JSDoc `/** */`, Javadoc, Go `// `, Rust `///`) the parser hands us declaration source that doesn't include the leading comment block, so we can't tell from the artifact alone whether the author wrote one. Those symbols are reported as `undetected`, not as `undocumented`.

| Language | Symbols not yet measurable |
|---|---|
| `typescript` | 6 |

### Undocumented public symbols

First 12 of 184 undocumented symbols (public-name heuristic).

| Symbol | Kind | Source |
|---|---|---|
| `event-library/src/event_library/config.py::Settings` | `class` | `event-library/src/event_library/config.py:5` |
| `event-library/src/event_library/config.py::Settings.Config` | `class` | `event-library/src/event_library/config.py:9` |
| `event-library/src/event_library/event_service.py::KafkaEventService` | `class` | `event-library/src/event_library/event_service.py:187` |
| `event-library/src/event_library/publish_service.py::KafkaPublishService.close` | `function` | `event-library/src/event_library/publish_service.py:192` |
| `src/reinvention_ai_auth_shim/decision_client.py::check_decision` | `function` | `src/reinvention_ai_auth_shim/decision_client.py:10` |
| `src/reinvention_ai_auth_shim/fastapi_adapter.py::AuthShimMiddleware` | `class` | `src/reinvention_ai_auth_shim/fastapi_adapter.py:63` |
| `src/reinvention_ai_auth_shim/fastapi_adapter.py::AuthShimMiddleware.dispatch` | `function` | `src/reinvention_ai_auth_shim/fastapi_adapter.py:68` |
| `src/reinvention_ai_auth_shim/fastapi_adapter.py::get_token_claims` | `function` | `src/reinvention_ai_auth_shim/fastapi_adapter.py:119` |
| `src/reinvention_ai_auth_shim/jwt_validator.py::validate_token` | `function` | `src/reinvention_ai_auth_shim/jwt_validator.py:91` |
| `src/reinvention_ai_auth_shim/models.py::TokenClaims` | `class` | `src/reinvention_ai_auth_shim/models.py:4` |
| `src/reinvention_ai_auth_shim/models.py::extract_realm` | `function` | `src/reinvention_ai_auth_shim/models.py:11` |
| `src/reinvention_ai_auth_shim/models.py::build_token_claims` | `function` | `src/reinvention_ai_auth_shim/models.py:21` |

### Entities with no field descriptions

First 12 entities whose fields are all undocumented. ORM-aware plugins (SQLAlchemy `Column(comment=...)`, TypeORM `@Column({ comment: ... })`, Django `help_text=...`) populate this field — empty here means the schema doesn't carry one.

| Entity | Fields | Source |
|---|---|---|
| `IngestionResponse` | 11 | `QATests/RIAI-698/riai698.shared.ts:14` |
| `BatchIngestionEntry` | 3 | `QATests/RIAI-698/riai698.shared.ts:35` |
| `TablePersistenceVerificationResponse` | 4 | `QATests/RIAI-698/riai698.shared.ts:43` |
| `SourceMetadataVerificationResponse` | 3 | `QATests/RIAI-698/riai698.shared.ts:52` |
| `IngestionDetailResponse` | 5 | `QATests/RIAI-698/riai698.shared.ts:60` |
| `RetrievalResponse` | 12 | `QATests/RIAI-698/riai698.shared.ts:300` |
| `Settings` | 2 | `event-library/src/event_library/config.py:5` |
| `EventContext` | 20 | `event-library/src/event_library/event_service.py:26` |
| `KafkaEvent` | 25 | `event-library/src/event_library/event_service.py:59` |
| `TokenClaims` | 3 | `src/reinvention_ai_auth_shim/models.py:4` |
| `TenantConfigTable` | 39 | `src/reinvention_ai_enterprise_memory/config/database.py:72` |
| `ProjectsTable` | 12 | `src/reinvention_ai_enterprise_memory/config/database.py:137` |

### Modules with no README

First 12 modules without a `README{.md,.rst,.txt}` file directly inside the module directory.

- `.github/workflows`
- `QATests/config`
- `QATests/testData`
- `QATests/utils`
- `deploy/k8s`
- `deploy`
- `dev_setup`
- `docs`
- `event-library/src/event_library`
- `event-library/tests`
- `k8s/base`
- `k8s/base/external-services`

### Public symbols with no test reference

First 12 of 443 public symbols whose short name doesn't appear in any test file's source. Searched across **29** test file(s) detected by path convention. Substring-based: a comment in a test file that mentions the symbol counts as a reference, so the real number is a lower bound on under-tested code.

| Symbol | Kind | Source |
|---|---|---|
| `QATests/RIAI-698/riai698.shared.ts::IngestionResponse` | `interface` | `QATests/RIAI-698/riai698.shared.ts:14` |
| `QATests/RIAI-698/riai698.shared.ts::BatchIngestionEntry` | `interface` | `QATests/RIAI-698/riai698.shared.ts:35` |
| `QATests/RIAI-698/riai698.shared.ts::TablePersistenceVerificationResponse` | `interface` | `QATests/RIAI-698/riai698.shared.ts:43` |
| `QATests/RIAI-698/riai698.shared.ts::SourceMetadataVerificationResponse` | `interface` | `QATests/RIAI-698/riai698.shared.ts:52` |
| `QATests/RIAI-698/riai698.shared.ts::IngestionDetailResponse` | `interface` | `QATests/RIAI-698/riai698.shared.ts:60` |
| `dev_setup/create_tenant.py::create_tenant` | `function` | `dev_setup/create_tenant.py:32` |
| `dev_setup/litellm_team.py::LiteLLMTeam` | `class` | `dev_setup/litellm_team.py:13` |
| `dev_setup/litellm_team.py::LiteLLMTeam.verify_connection` | `function` | `dev_setup/litellm_team.py:29` |
| `dev_setup/litellm_team.py::LiteLLMTeam.create_team` | `function` | `dev_setup/litellm_team.py:54` |
| `dev_setup/litellm_team.py::LiteLLMTeam.get_team_info` | `function` | `dev_setup/litellm_team.py:133` |
| `dev_setup/litellm_team.py::LiteLLMTeam.update_team` | `function` | `dev_setup/litellm_team.py:165` |
| `dev_setup/litellm_team.py::LiteLLMTeam.generate_team_key` | `function` | `dev_setup/litellm_team.py:207` |

---

## Pipeline health

These are operational counters — useful for triaging a degraded run, not for measuring the codebase itself.

### Ingestion

| Signal | Count |
|---|---|
| Parsed files | 1972 |
| File summaries | 1972 |
| Module summaries | 47 |
| Indexable chunks in vector store (Ask coverage) | 2776 |
| File summaries that fell back to a degraded summary | 25 |
| Module summaries that fell back to a degraded summary | 8 |

### Static analysis

| Signal | Count |
|---|---|
| HTTP routes detected | 7 |
| Routes with no resolved handler | 0 |
| Entities detected | 32 |
| Entities with no extracted fields | 0 |

### Runtime behaviour

| Signal | Count |
|---|---|
| Sequence flows derived | 7 |
| Flows with zero call-edge steps | 0 |

### Diagrams

| Signal | Count |
|---|---|
| Diagrams rendered | 9 |
| Diagrams skipped (with a reason) | 0 |
