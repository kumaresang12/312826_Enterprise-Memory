# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Per-module quality bands

One row per module. Banding scheme matches Code Health and Security so reviewer surfaces feel consistent: 🟢 ≥ 90%, 🟡 ≥ 70%, 🟠 ≥ 40%, 🔴 < 40%. Empty cells (—) mean the signal isn't measurable for that module — typically zero documentable symbols, or a language whose docstring detector hasn't shipped.

| Module | Test cov | Doc cov | README | Symbols |
|---|---|---|---|---|
| `.github/workflows` | — | — | 🔴 no | 0 public |
| `QATests` | — | — | 🟢 yes | 0 public |
| `QATests/RIAI-698` | 🔴 16% | — | 🟢 yes | 6 public |
| `QATests/config` | — | — | 🔴 no | 0 public |
| `QATests/testData` | — | — | 🔴 no | 0 public |
| `QATests/utils` | — | — | 🔴 no | 0 public |
| `deploy` | — | — | 🔴 no | 0 public |
| `deploy/k8s` | — | — | 🔴 no | 0 public |
| `dev_setup` | 🔴 11% | 🟢 100% | 🔴 no | 9 public |
| `docs` | — | — | 🔴 no | 0 public |
| `event-library` | — | — | 🟢 yes | 0 public |
| `event-library/src/event_library` | 🟠 45% | 🟠 63% | 🔴 no | 11 public |
| `event-library/tests` | — | — | 🔴 no | 0 public |
| `k8s` | — | — | 🟢 yes | 0 public |
| `k8s/base` | — | — | 🔴 no | 0 public |
| `k8s/base/external-services` | — | — | 🔴 no | 0 public |
| `k8s/base/kafka-topic` | — | — | 🔴 no | 0 public |
| `k8s/overlays/development` | — | — | 🔴 no | 0 public |
| `k8s/overlays/performance` | — | — | 🔴 no | 0 public |
| `k8s/overlays/production` | — | — | 🔴 no | 0 public |
| `k8s/overlays/sandbox` | — | — | 🔴 no | 0 public |
| `k8s/overlays/test` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_auth_shim` | 🟠 45% | 🔴 9% | 🔴 no | 11 public |
| `src/reinvention_ai_enterprise_memory` | 🔴 12% | 🟡 75% | 🔴 no | 8 public |
| `src/reinvention_ai_enterprise_memory/config` | 🔴 33% | 🟠 55% | 🔴 no | 9 public |
| `src/reinvention_ai_enterprise_memory/core` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_enterprise_memory/core/adapters` | 🔴 25% | 🟢 100% | 🔴 no | 54 public |
| `src/reinvention_ai_enterprise_memory/core/chunkers` | 🟠 40% | 🟢 100% | 🔴 no | 25 public |
| `src/reinvention_ai_enterprise_memory/core/orchestrators` | 🔴 0% | 🟢 100% | 🔴 no | 16 public |
| `src/reinvention_ai_enterprise_memory/core/parsers` | 🔴 0% | 🟢 92% | 🔴 no | 41 public |
| `src/reinvention_ai_enterprise_memory/core/processors` | 🔴 27% | 🟢 100% | 🔴 no | 11 public |
| `src/reinvention_ai_enterprise_memory/core/ranking` | 🔴 12% | 🟢 100% | 🔴 no | 8 public |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers` | 🔴 26% | 🟢 100% | 🔴 no | 19 public |
| `src/reinvention_ai_enterprise_memory/core/vectorstores` | 🔴 9% | 🟢 92% | 🔴 no | 52 public |
| `src/reinvention_ai_enterprise_memory/data/arc/assets` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_enterprise_memory/data/arc/companions` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries` | — | — | 🔴 no | 0 public |
| `src/reinvention_ai_enterprise_memory/jobs` | 🟢 100% | 🔴 0% | 🔴 no | 1 public |
| `src/reinvention_ai_enterprise_memory/middleware` | 🔴 0% | 🔴 28% | 🔴 no | 7 public |
| `src/reinvention_ai_enterprise_memory/models` | 🔴 19% | 🟡 76% | 🔴 no | 21 public |
| `src/reinvention_ai_enterprise_memory/repositories` | 🔴 22% | 🟢 100% | 🔴 no | 36 public |
| `src/reinvention_ai_enterprise_memory/services` | 🔴 35% | 🟡 87% | 🔴 no | 48 public |
| `src/reinvention_ai_enterprise_memory/services/arc` | 🔴 8% | 🟢 100% | 🔴 no | 12 public |
| `src/reinvention_ai_enterprise_memory/utils` | 🔴 5% | 🟢 92% | 🔴 no | 130 public |
| `tests` | — | — | 🔴 no | 0 public |
