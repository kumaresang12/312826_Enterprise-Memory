import * as path from 'path';

/**
 * Centralized test configuration for QATests API tests.
 * All test values are defined here and committed to git for team consistency.
 *
 * Security: No sensitive data - uses test environment endpoints only.
 * Maintainability: Single source of truth for all test suite configurations.
 */

// ═══════════════════════════════════════════════════════════════════════════
// Base API Configuration
// ═══════════════════════════════════════════════════════════════════════════

export const baseConfig = {
  /**
   * Base URL for the API endpoint.
   * Override via `API_BASE_URL` env var for different environments.
   * Defaults to shared test environment ALB.
   */
  baseURL:
    process.env.API_BASE_URL ||
    'http://enterprise-memory-alb-637400013.us-east-1.elb.amazonaws.com',

  /**
   * API request timeout in milliseconds.
   * Set to 2 minutes to accommodate file uploads.
   */
  timeout: 120000,
} as const;

// ═══════════════════════════════════════════════════════════════════════════
// RIAI-698: Ingestion Test Suite Configuration
// ═══════════════════════════════════════════════════════════════════════════

export const riai698Config = {
  endpoint: '/v1/ingestions',
  testDataDir: path.join(__dirname, '..', 'testData'),
  tenantId: 'tenantv',
  classificationContext: 'sop',
  /** Override via `AUTH_TOKEN` env var. Default is a non-functional placeholder. */
  authToken: process.env.AUTH_TOKEN || 'Bearer test-token-replace-me',
  language: 'en',
  productCaller: 'bruno-api-client',
  successHttpCodes: [200, 202] as const,
  allowedStatuses: ['SUCCESS', 'COMPLETED', 'PROCESSING', 'PENDING'] as const,
  ingestionIdRegex: /^[a-f0-9-]{36}$/i,
  batchModeFieldName: 'batch_mode',
  batchModeEnabledValue: 'true',
  tableSuffix: 'Ingestions',
  /** Set to a path (e.g. '/v1/tables/verify') to enable table persistence checks. */
  tableVerificationEndpoint: undefined as string | undefined,
  traceHeaderName: 'trace_id',
  sourceIdHeaderName: 'source_id',
  sourceIdFieldName: 'source_id',
  sourceIdTransport: 'header',
  /** Set to a path (e.g. '/v1/sources/verify') to enable source metadata checks. */
  sourceVerificationEndpoint: undefined as string | undefined,
  sourceMetadataKeyCandidates: ['source_id', 'sourceId'],
  errorCodeKeyCandidates: ['error_code', 'code', 'error', 'detail'],
  errorMessageKeyCandidates: ['error_message', 'message', 'detail', 'error_description'],
  ingestionIdFieldName: 'ingestion_id',
  ingestionByIdPathTemplate: '/v1/ingestions/{ingestion_id}',
  otherTenantId: 'tenantm',
  reliabilitySlaMs: 30000,
  reliabilityIterations: 3,
  backwardCompatibilityFiles: {
    legacyFile: 'sample.txt',
    newFile: 'Mandatory Actions to complete.docx',
  } as const,
  singleFileCases: [
    {
      testCaseId: 'TC_69801_001',
      fileLabel: 'PDF',
      fileName: 'Links NJX ATCI (Lat-Exec)_Day 1_FY26,Q2 7.pdf',
    },
    {
      testCaseId: 'TC_69801_002',
      fileLabel: 'DOCX',
      fileName: 'Mandatory Actions to complete.docx',
    },
    {
      testCaseId: 'TC_69801_003',
      fileLabel: 'TXT',
      fileName: 'sample.txt',
    },
  ] as const,
  batchScenarioFiles: [
    'Links NJX ATCI (Lat-Exec)_Day 1_FY26,Q2 7.pdf',
    'Mandatory Actions to complete.docx',
    'sample.txt',
  ] as const,
  versionedIngestionFiles: {
    baseFile: 'sample.txt',
    amendedFile: 'sop_document.txt',
  } as const,
  batchFailureStatusKeywords: ['FAILED', 'FAILURE', 'ERROR', 'REJECTED', 'INVALID'],
  batchPartialFailureScenario: {
    validFiles: ['sample.txt', 'Mandatory Actions to complete.docx'],
    failingFileName: 'SOP_Very_Large_Unique_Test_File.pdf',
  } as const,
} as const;
