import * as fs from 'fs';
import * as path from 'path';

import type { AxiosResponse } from 'axios';
import FormData from 'form-data';

import { riai698Config } from '../config/test.config';
import { apiClient } from '../utils/apiClient';
import { fileExists, generateGuid } from '../utils/fileHelper';

// ═══════════════════════════════════════════════════════════════════════════
// Type Definitions
// ═══════════════════════════════════════════════════════════════════════════
export interface IngestionResponse {
  ingestion_id?: string;
  status?: string;
  filename?: string;
  metadata?: {
    version?: number;
    [key: string]: unknown;
  };
  batch_info?: {
    total_files?: number;
    ingestions?: Array<{
      ingestion_id: string;
      status: string;
      filename?: string;
      [key: string]: unknown;
    }>;
  } | null;
  [key: string]: unknown;
}

/** Single file entry in batch response */
export interface BatchIngestionEntry {
  ingestion_id?: string;
  status?: string;
  filename?: string;
  [key: string]: unknown;
}

/** Table verification response (optional feature) */
export interface TablePersistenceVerificationResponse {
  ingestion_id: string;
  table_name: string;
  persisted: boolean;
  status?: string;
  [key: string]: unknown;
}

/** Source metadata verification response (optional feature) */
export interface SourceMetadataVerificationResponse {
  ingestion_id: string;
  source_id: string;
  persisted: boolean;
  [key: string]: unknown;
}

/** Get ingestion details response */
export interface IngestionDetailResponse {
  ingestion_id?: string;
  status?: string;
  filename?: string;
  metadata?: {
    version?: number;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

/** Header keys for ingestion requests */
export type IngestionHeaderKey =
  | 'authorization'
  | 'tenant-id'
  | 'classification-context'
  | 'language'
  | 'x-productCaller'
  | 'x-transactionId';

/** Custom headers for ingestion */
export type IngestionCustomHeaders = Record<string, string>;

// ═══════════════════════════════════════════════════════════════════════════
// Helper Functions - Headers & Payloads
// ═══════════════════════════════════════════════════════════════════════════

/** Builds standard ingestion request headers */
export const buildIngestionHeaders = (
  classificationContext: string = riai698Config.classificationContext
) => ({
  authorization: riai698Config.authToken,
  'tenant-id': riai698Config.tenantId,
  'classification-context': classificationContext,
  language: riai698Config.language,
  'x-productCaller': riai698Config.productCaller,
  'x-transactionId': generateGuid(),
});

/** Creates multipart form data for file upload */
export const createIngestionPayload = (
  fileNames: readonly string[],
  options?: { batchMode?: boolean; extraFields?: Record<string, string> }
): FormData => {
  const formData = new FormData();

  for (const fileName of fileNames) {
    const filePath = path.join(riai698Config.testDataDir, fileName);
    if (!fileExists(filePath)) {
      throw new Error(`Test data file not found: ${fileName}`);
    }
    formData.append('files', fs.createReadStream(filePath), fileName);
  }

  if (options?.batchMode) {
    formData.append(riai698Config.batchModeFieldName, riai698Config.batchModeEnabledValue);
  }

  if (options?.extraFields) {
    Object.entries(options.extraFields).forEach(([key, value]) => formData.append(key, value));
  }

  return formData;
};

// ═══════════════════════════════════════════════════════════════════════════
// API Call Functions
// ═══════════════════════════════════════════════════════════════════════════

/** Uploads documents for ingestion */
export const ingestDocuments = async (
  fileNames: readonly string[],
  options?: {
    batchMode?: boolean;
    classificationContext?: string;
    extraFields?: Record<string, string>;
    customHeaders?: IngestionCustomHeaders;
    existingIngestionId?: string;
    sourceId?: string;
  }
): Promise<AxiosResponse<IngestionResponse>> => {
  const extraFields: Record<string, string> = {
    ...(options?.extraFields || {}),
  };

  if (options?.existingIngestionId) {
    extraFields[riai698Config.ingestionIdFieldName] = options.existingIngestionId;
  }

  if (options?.sourceId && riai698Config.sourceIdTransport.toLowerCase() === 'form') {
    extraFields[riai698Config.sourceIdFieldName] = options.sourceId;
  }

  const customHeaders: IngestionCustomHeaders = {
    ...(options?.customHeaders || {}),
  };

  if (options?.sourceId && riai698Config.sourceIdTransport.toLowerCase() !== 'form') {
    customHeaders[riai698Config.sourceIdHeaderName] = options.sourceId;
  }

  const formData = createIngestionPayload(fileNames, {
    batchMode: options?.batchMode,
    extraFields,
  });

  return apiClient.post<IngestionResponse>(riai698Config.endpoint, formData, {
    headers: {
      ...buildIngestionHeaders(options?.classificationContext),
      ...formData.getHeaders(),
      ...customHeaders,
    },
    maxBodyLength: Infinity,
    maxContentLength: Infinity,
  });
};

/** Uploads documents with custom header control (for testing missing headers) */
export const ingestDocumentsWithHeaderOverrides = async (
  fileNames: readonly string[],
  options?: {
    batchMode?: boolean;
    classificationContext?: string;
    extraFields?: Record<string, string>;
    omitHeaders?: IngestionHeaderKey[];
    customHeaders?: IngestionCustomHeaders;
    existingIngestionId?: string;
    sourceId?: string;
  }
): Promise<AxiosResponse<IngestionResponse>> => {
  const extraFields: Record<string, string> = {
    ...(options?.extraFields || {}),
  };

  if (options?.existingIngestionId) {
    extraFields[riai698Config.ingestionIdFieldName] = options.existingIngestionId;
  }

  if (options?.sourceId && riai698Config.sourceIdTransport.toLowerCase() === 'form') {
    extraFields[riai698Config.sourceIdFieldName] = options.sourceId;
  }

  const customHeaders: IngestionCustomHeaders = {
    ...(options?.customHeaders || {}),
  };

  if (options?.sourceId && riai698Config.sourceIdTransport.toLowerCase() !== 'form') {
    customHeaders[riai698Config.sourceIdHeaderName] = options.sourceId;
  }

  const formData = createIngestionPayload(fileNames, {
    batchMode: options?.batchMode,
    extraFields,
  });

  const requestHeaders: Record<string, string> = {
    ...buildIngestionHeaders(options?.classificationContext),
    ...formData.getHeaders(),
    ...customHeaders,
  };

  (options?.omitHeaders || []).forEach((headerKey) => {
    delete requestHeaders[headerKey];
  });

  return apiClient.post<IngestionResponse>(riai698Config.endpoint, formData, {
    headers: requestHeaders,
    maxBodyLength: Infinity,
    maxContentLength: Infinity,
  });
};

/** Gets ingestion details by ID */
export const getIngestionById = async (
  ingestionId: string,
  options?: {
    tenantId?: string;
    classificationContext?: string;
    language?: string;
  }
): Promise<AxiosResponse<IngestionDetailResponse>> => {
  const headers = {
    ...buildIngestionHeaders(options?.classificationContext),
    ...(options?.tenantId ? { 'tenant-id': options.tenantId } : {}),
    ...(options?.language ? { language: options.language } : {}),
  };

  const url = riai698Config.ingestionByIdPathTemplate.replace('{ingestion_id}', ingestionId);
  return apiClient.get<IngestionDetailResponse>(url, { headers });
};

// ═══════════════════════════════════════════════════════════════════════════
// Optional Verification Functions (only if endpoints configured)
// ═══════════════════════════════════════════════════════════════════════════

/** Verifies table persistence (requires configured endpoint) */
export const verifyTablePersistence = async (
  ingestionId: string,
  expectedTableName: string
): Promise<AxiosResponse<TablePersistenceVerificationResponse>> => {
  if (!riai698Config.tableVerificationEndpoint) {
    throw new Error('tableVerificationEndpoint is not configured in test.config.ts');
  }
  return apiClient.get<TablePersistenceVerificationResponse>(
    riai698Config.tableVerificationEndpoint,
    {
      headers: buildIngestionHeaders(),
      params: {
        ingestion_id: ingestionId,
        expected_table: expectedTableName,
      },
    }
  );
};

/** Verifies source metadata persistence (requires configured endpoint) */
export const verifySourceMetadataPersistence = async (
  ingestionId: string,
  sourceId: string
): Promise<AxiosResponse<SourceMetadataVerificationResponse>> => {
  if (!riai698Config.sourceVerificationEndpoint) {
    throw new Error('sourceVerificationEndpoint is not configured in test.config.ts');
  }
  return apiClient.get<SourceMetadataVerificationResponse>(
    riai698Config.sourceVerificationEndpoint,
    {
      headers: buildIngestionHeaders(),
      params: {
        ingestion_id: ingestionId,
        source_id: sourceId,
      },
    }
  );
};

// ═══════════════════════════════════════════════════════════════════════════
// Utility Functions
// ═══════════════════════════════════════════════════════════════════════════

/** Response contract for the retrieval API */
export interface RetrievalResponse {
  search_query?: string;
  total_results?: number;
  current_page?: number;
  chunks_per_page?: number;
  total_pages?: number;
  chunks?: Array<{
    chunk_id?: string;
    chunk_text?: string;
    file_name?: string;
    cosine_similarity?: number;
    ingestion_id?: string;
    [key: string]: unknown;
  }>;
  metadata?: Record<string, unknown>;
  [key: string]: unknown;
}

/** Executes a retrieval request against /v1/retrieval */
export const retrieveDocuments = async (options?: {
  ingestionId?: string;
  searchQuery?: string;
  topK?: number;
  similarityThreshold?: number;
  version?: number;
  tenantId?: string;
  classificationContext?: string;
  language?: string;
  omitHeaders?: Array<'tenant-id' | 'classification-context' | 'language'>;
  optionalHeaders?: Record<string, string>;
}): Promise<AxiosResponse<RetrievalResponse>> => {
  const headers: Record<string, string> = {
    authorization: riai698Config.authToken,
    'tenant-id': options?.tenantId || riai698Config.tenantId,
    'classification-context': options?.classificationContext || riai698Config.classificationContext,
    language: options?.language || riai698Config.language,
    'x-productCaller': riai698Config.productCaller,
    'x-transactionId': generateGuid(),
    ...(options?.optionalHeaders || {}),
  };

  (options?.omitHeaders || []).forEach((key) => delete headers[key]);

  const body: Record<string, unknown> = {
    search_query: options?.searchQuery || 'test retrieval query',
  };

  if (options?.ingestionId) body.ingestion_id = options.ingestionId;
  if (typeof options?.topK === 'number') body.top_k = options.topK;
  if (typeof options?.similarityThreshold === 'number')
    body.similarity_threshold = options.similarityThreshold;
  if (typeof options?.version === 'number') body.version = options.version;

  return apiClient.post<RetrievalResponse>('/v1/retrieval', body, {
    headers,
    params: {
      tenant_id: options?.tenantId || riai698Config.tenantId,
      'classification-context':
        options?.classificationContext || riai698Config.classificationContext,
    },
  });
};

/** Builds expected table name from headers */
export const buildExpectedIngestionTableName = (
  tenantId: string = riai698Config.tenantId,
  classificationContext: string = riai698Config.classificationContext,
  language: string = riai698Config.language
): string => {
  const sanitize = (value: string): string => value.replace(/[^a-zA-Z0-9_]/g, '_');
  return `${sanitize(tenantId)}_${sanitize(classificationContext)}_${sanitize(language)}_${riai698Config.tableSuffix}`;
};

/** Extracts source_id from response metadata */
export const getSourceIdFromMetadata = (
  response: AxiosResponse<IngestionResponse>
): string | undefined => {
  const metadata = response.data.metadata as Record<string, unknown> | undefined;
  if (!metadata) return undefined;

  for (const key of riai698Config.sourceMetadataKeyCandidates) {
    const value = metadata[key];
    if (typeof value === 'string' && value.trim().length > 0) {
      return value;
    }
  }
  return undefined;
};

/** Extracts version number from response metadata */
export const getIngestionVersion = (
  response: AxiosResponse<{ metadata?: { version?: number; [key: string]: unknown } }>
): number | undefined => {
  const version = response.data.metadata?.version;
  return typeof version === 'number' ? version : undefined;
};

// ═══════════════════════════════════════════════════════════════════════════
// Assertion Functions
// ═══════════════════════════════════════════════════════════════════════════

/** Asserts error response has proper structure */
export const assertErrorResponseContract = (
  response: AxiosResponse<IngestionResponse>,
  options?: { expectedStatusFamily?: 4 | 5 }
): void => {
  // Verify status code range
  if (options?.expectedStatusFamily === 5) {
    expect(response.status).toBeGreaterThanOrEqual(500);
    expect(response.status).toBeLessThan(600);
  } else {
    expect(response.status).toBeGreaterThanOrEqual(400);
    expect(response.status).toBeLessThan(500);
  }

  const payload = response.data as Record<string, unknown>;

  // Find error code
  const errorCode = riai698Config.errorCodeKeyCandidates
    .map((key) => payload[key])
    .find((value) => value !== undefined && value !== null);

  // Find error message
  const normalizeMessage = (value: unknown): string | undefined => {
    if (typeof value === 'string' && value.trim().length > 0) return value.trim();
    if (Array.isArray(value)) {
      const messages = value
        .map((item) => {
          if (typeof item === 'string') return item;
          if (item && typeof item === 'object') {
            const obj = item as Record<string, unknown>;
            return (obj.msg || obj.message || obj.detail || '').toString();
          }
          return '';
        })
        .filter((item) => item.trim().length > 0)
        .join(' | ');
      return messages.length > 0 ? messages : undefined;
    }
    return undefined;
  };

  const errorMessage = riai698Config.errorMessageKeyCandidates
    .map((key) => normalizeMessage(payload[key]))
    .find((value) => typeof value === 'string' && value.length > 0);

  expect(errorCode).toBeDefined();
  expect(errorMessage).toBeDefined();
};

/** Asserts single file ingestion response */
export const assertSingleFileContract = (
  response: AxiosResponse<IngestionResponse>,
  expectedFileName: string
): void => {
  expect(riai698Config.successHttpCodes).toContain(response.status as 200 | 202);
  expect(response.data.ingestion_id).toMatch(riai698Config.ingestionIdRegex);
  expect(riai698Config.allowedStatuses).toContain(
    (response.data.status || '').toUpperCase() as 'SUCCESS' | 'COMPLETED' | 'PROCESSING' | 'PENDING'
  );
  expect(response.data.filename).toBe(expectedFileName);
  expect(response.data.batch_info ?? null).toBeNull();
};

/** Asserts batch ingestion response */
export const assertBatchFileContract = (
  response: AxiosResponse<IngestionResponse>,
  expectedFilesCount: number
): void => {
  expect(riai698Config.successHttpCodes).toContain(response.status as 200 | 202);
  expect(response.data.batch_info).toBeDefined();

  const ingestions = response.data.batch_info?.ingestions || [];
  expect(ingestions.length).toBe(expectedFilesCount);

  if (response.data.batch_info?.total_files !== undefined) {
    expect(response.data.batch_info.total_files).toBe(expectedFilesCount);
  }

  // Verify unique ingestion IDs
  const ingestionIds = ingestions.map((entry) => entry.ingestion_id);
  expect(new Set(ingestionIds).size).toBe(expectedFilesCount);

  // Verify each entry
  ingestions.forEach((entry) => {
    expect(entry.ingestion_id).toMatch(riai698Config.ingestionIdRegex);
    expect(riai698Config.allowedStatuses).toContain(
      (entry.status || '').toUpperCase() as 'SUCCESS' | 'COMPLETED' | 'PROCESSING' | 'PENDING'
    );
  });
};

/** Asserts batch partial failure (some files succeed, some fail) */
export const assertBatchPartialFailureContract = (
  response: AxiosResponse<IngestionResponse>,
  expectedTotalFiles: number,
  expectedSuccessfulFileNames: string[],
  expectedFailingFileName: string
): void => {
  expect(riai698Config.successHttpCodes).toContain(response.status as 200 | 202);
  expect(response.data.batch_info).toBeDefined();

  const ingestions = (response.data.batch_info?.ingestions || []) as BatchIngestionEntry[];
  const batchTotalFiles = response.data.batch_info?.total_files;

  const successStatusSet = new Set(
    riai698Config.allowedStatuses.map((value) => value.toUpperCase())
  );

  const successEntries = ingestions.filter((entry) =>
    successStatusSet.has((entry.status || '').toUpperCase())
  );

  // Verify successful files are present with valid ingestion IDs
  expectedSuccessfulFileNames.forEach((fileName) => {
    const match = successEntries.find(
      (entry) => (entry.filename || '').toLowerCase() === fileName.toLowerCase()
    );
    expect(match).toBeDefined();
    expect(match?.ingestion_id).toMatch(riai698Config.ingestionIdRegex);
  });

  // Verify exactly the expected number of successful ingestions
  expect(successEntries.length).toBe(expectedSuccessfulFileNames.length);

  // Verify batch_info.total_files matches actual successful ingestions (corrupted file is silently dropped)
  expect(ingestions.length).toBe(expectedSuccessfulFileNames.length);
  if (batchTotalFiles !== undefined) {
    expect(batchTotalFiles).toBe(expectedSuccessfulFileNames.length);
  }

  // Verify corrupted file is NOT in the response (silently dropped)
  const hasCorruptedFileInResponse = ingestions.some(
    (entry) => (entry.filename || '').toLowerCase() === expectedFailingFileName.toLowerCase()
  );
  expect(hasCorruptedFileInResponse).toBe(false);
};

/** Asserts response contract consistency */
export const assertResponseContractConsistency = (
  response: AxiosResponse<IngestionResponse>,
  options?: { batchMode?: boolean }
): void => {
  expect(riai698Config.successHttpCodes).toContain(response.status as 200 | 202);
  expect(typeof response.data.status).toBe('string');
  expect((response.data.status || '').length).toBeGreaterThan(0);

  const topLevelId = (response.data as Record<string, unknown>).ingestion_id;
  const hasSingleId =
    typeof topLevelId === 'string' && riai698Config.ingestionIdRegex.test(topLevelId);
  const hasIdList = Array.isArray(topLevelId) && topLevelId.length > 0;
  const batchEntries = response.data.batch_info?.ingestions as BatchIngestionEntry[] | undefined;
  const hasBatchEntries = Array.isArray(batchEntries) && batchEntries.length > 0;

  expect(hasSingleId || hasIdList || hasBatchEntries).toBe(true);

  if (options?.batchMode) {
    expect(response.data.batch_info).toBeDefined();
    expect(hasBatchEntries).toBe(true);
  }
};
