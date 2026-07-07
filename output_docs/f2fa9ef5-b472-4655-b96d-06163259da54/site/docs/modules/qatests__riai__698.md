# Module — `QATests/RIAI-698`

_Domain hint: `Data ingestion QA / integration testing`_

> ⚠️ This module summary is **degraded** — produced without a real LLM response. Treat the responsibility line as a heuristic.

## Responsibility

Houses the RIAI-698 integration test suite covering 14 ingestion scenarios — single/batch file ingestion, versioned vs. non-versioned ingestion, dynamic table naming, mandatory header validation, source identification, response contract consistency, error handling, batch mode handling, backward compatibility, optional observability, reliability/performance, security & tenant isolation. The suite is anchored by `riai698.shared.ts`, which centralizes TypeScript interfaces for ingestion, batch, persistence, metadata, and retrieval API responses shared across all specs. It composes utilities from `QATests/utils` (e.g., `apiClient`, `fileHelper`) and reads environment from `QATests/config/test.config` to drive end-to-end validation of the ingestion pipeline.

## Public surface

- `IngestionResponse`
- `BatchIngestionEntry`
- `TablePersistenceVerificationResponse`
- `SourceMetadataVerificationResponse`
- `IngestionDetailResponse`
- `IngestionHeaderKey`
- `RetrievalResponse`

## Collaborators

- `QATests/config`
- `QATests/utils`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `QATests/RIAI-698/README.md` | Documentation file describing the RIAI-698 ingestion integration test suite. It outlines 14 scena… | — |
| `QATests/RIAI-698/backwardCompatibility.integration.spec.ts` | This is a test specification file for RIAI-698 backward compatibility integration testing. It imp… | — |
| `QATests/RIAI-698/batchFileIngestion.integration.spec.ts` | Integration test file for batch file ingestion functionality related to RIAI-698. Contains test c… | — |
| `QATests/RIAI-698/batchModeHandling.integration.spec.ts` | Integration test file for RIAI-698 batch mode handling. This file verifies batch processing funct… | — |
| `QATests/RIAI-698/dynamicTableNaming.integration.spec.ts` | Integration test file for dynamic table naming functionality (RIAI-698). It imports test configur… | — |
| `QATests/RIAI-698/errorHandling.integration.spec.ts` | Integration test file for error handling scenarios related to RIAI-698. Tests error conditions an… | — |
| `QATests/RIAI-698/mandatoryHeaderValidation.integration.spec.ts` | Integration test file for RIAI-698 that validates mandatory header requirements. Tests shared fun… | — |
| `QATests/RIAI-698/newIngestionWithoutVersioning.integration.spec.ts` | Integration test file for RIAI-698 that tests new ingestion functionality without versioning enab… | — |
| `QATests/RIAI-698/optionalObservabilitySupport.integration.spec.ts` | Integration test file for RIAI-698 that verifies optional observability support functionality. Te… | — |
| `QATests/RIAI-698/reliabilityPerformance.integration.spec.ts` | Integration test file for RIAI-698 focusing on reliability and performance testing. Imports test… | — |
| `QATests/RIAI-698/responseContractConsistency.integration.spec.ts` | Integration test file for RIAI-698 that verifies response contract consistency. It validates that… | — |
| `QATests/RIAI-698/riai698.shared.ts` | Provides shared TypeScript interfaces and types for RIAI-698 QA tests, defining API response stru… | `IngestionResponse`, `BatchIngestionEntry`, `TablePersistenceVerificationResponse`, … (+4) |
| `QATests/RIAI-698/securityTenantIsolation.integration.spec.ts` | (no purpose returned) | — |
| `QATests/RIAI-698/singleFileIngestion.integration.spec.ts` | Integration test file for RIAI-698 that tests single file ingestion functionality. It imports tes… | — |
| `QATests/RIAI-698/sourceIdentification.integration.spec.ts` | Integration test file for RIAI-698 that verifies source identification functionality. It appears… | — |
| `QATests/RIAI-698/versionedIngestion.integration.spec.ts` | Integration test file for versioned ingestion functionality related to RIAI-698. This file appear… | — |

---

See also: [Modules index](index.md) — every module in this run.
