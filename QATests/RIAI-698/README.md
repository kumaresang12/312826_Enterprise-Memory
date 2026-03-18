# RIAI-698 Ingestion Integration Suite

This folder contains the complete integration coverage for the RIAI-698
ingestion story.

## What was implemented

- 14 scenario-focused integration tests (one primary scenario per file)
- 1 shared helper/config module used by all scenario tests for reusable
  assertions and centralized configuration
- All test values are defined in
  `packages/enterprise-memory/QATests/config/test.config.ts` (committed to git,
  no environment setup needed)

## Folder contents

- `singleFileIngestion.integration.spec.ts` — Scenario 1
- `batchFileIngestion.integration.spec.ts` — Scenario 2
- `dynamicTableNaming.integration.spec.ts` — Scenario 3
- `mandatoryHeaderValidation.integration.spec.ts` — Scenario 4
- `optionalObservabilitySupport.integration.spec.ts` — Scenario 5
- `versionedIngestion.integration.spec.ts` — Scenario 6
- `newIngestionWithoutVersioning.integration.spec.ts` — Scenario 7
- `sourceIdentification.integration.spec.ts` — Scenario 8
- `batchModeHandling.integration.spec.ts` — Scenario 9
- `responseContractConsistency.integration.spec.ts` — Scenario 10
- `errorHandling.integration.spec.ts` — Scenario 11
- `securityTenantIsolation.integration.spec.ts` — Scenario 12
- `backwardCompatibility.integration.spec.ts` — Scenario 13
- `reliabilityPerformance.integration.spec.ts` — Scenario 14
- `riai698.shared.ts` — centralized helpers, assertions, and dynamic config

## Scenario coverage matrix

| #   | Scenario                         | Test File                                           |
| --- | -------------------------------- | --------------------------------------------------- |
| 1   | Single File Ingestion            | `singleFileIngestion.integration.spec.ts`           |
| 2   | Batch File Ingestion             | `batchFileIngestion.integration.spec.ts`            |
| 3   | Dynamic Table Naming             | `dynamicTableNaming.integration.spec.ts`            |
| 4   | Mandatory Header Validation      | `mandatoryHeaderValidation.integration.spec.ts`     |
| 5   | Optional Observability Support   | `optionalObservabilitySupport.integration.spec.ts`  |
| 6   | Versioned Ingestion              | `versionedIngestion.integration.spec.ts`            |
| 7   | New Ingestion Without Versioning | `newIngestionWithoutVersioning.integration.spec.ts` |
| 8   | Source Identification            | `sourceIdentification.integration.spec.ts`          |
| 9   | Batch Mode Handling              | `batchModeHandling.integration.spec.ts`             |
| 10  | Response Contract Consistency    | `responseContractConsistency.integration.spec.ts`   |
| 11  | Error Handling                   | `errorHandling.integration.spec.ts`                 |
| 12  | Security & Tenant Isolation      | `securityTenantIsolation.integration.spec.ts`       |
| 13  | Backward Compatibility           | `backwardCompatibility.integration.spec.ts`         |
| 14  | Reliability & Performance        | `reliabilityPerformance.integration.spec.ts`        |

## Shared design (`riai698.shared.ts`)

All tests depend on `riai698Config` + common helper functions to avoid
duplication.

### Shared helper responsibilities

- Build standard ingestion headers and multipart payloads
- Execute ingestion requests (single, batch, amendment/version, source_id,
  trace_id)
- Validate common response contracts (single, batch, partial batch failure,
  error shape)
- Retrieve ingestion by ID for tenant isolation/reliability/backward-compat
  checks
- Optional verification hooks for table naming, source metadata, and trace
  propagation

## Configuration

All test values are defined in
`packages/enterprise-memory/QATests/config/test.config.ts` under
`riai698Config`. This file is committed to git so no local setup is needed.

To change the target environment, edit `baseConfig.baseURL` in
`packages/enterprise-memory/QATests/config/test.config.ts`.

## How to run

### Run full RIAI-698 folder

```bash
pnpm test:api -- "packages/enterprise-memory/QATests/RIAI-698" --runInBand --no-coverage
```

Or using npx:

```bash
npx jest "packages/enterprise-memory/QATests/RIAI-698" --runInBand --no-coverage
```

### Run individual scenario example

```bash
pnpm test:api -- "sourceIdentification.integration.test" --runInBand --no-coverage
```

Or using npx:

```bash
npx jest "sourceIdentification.integration.test" --runInBand --no-coverage
```
