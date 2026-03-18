import { riai698Config } from '../config/test.config';

import { ingestDocumentsWithHeaderOverrides, IngestionHeaderKey } from './riai698.shared';

/**
 * RIAI-698: Mandatory Header Validation Integration Tests
 * Security: Ensures API rejects ingestion requests missing mandatory tenant/context/language headers.
 * Green Software: Uses a compact parameterized suite with one shared ingestion helper.
 */
describe('RIAI-698 - Mandatory Header Validation', () => {
  const mandatoryHeaderCases: Array<{
    testCaseId: string;
    businessHeaderName: 'tenant_id' | 'classification_context' | 'language';
    headerKey: IngestionHeaderKey;
  }> = [
    {
      testCaseId: 'TC_69804_001',
      businessHeaderName: 'tenant_id',
      headerKey: 'tenant-id',
    },
    {
      testCaseId: 'TC_69804_002',
      businessHeaderName: 'classification_context',
      headerKey: 'classification-context',
    },
    {
      testCaseId: 'TC_69804_003',
      businessHeaderName: 'language',
      headerKey: 'language',
    },
  ];

  /**
   * Scenario 4
   * Given an ingestion request
   * When any mandatory header (tenant_id, classification_context, language) is missing
   * Then the API rejects the request with a validation error (4xx)
   */
  it.each(mandatoryHeaderCases)(
    '$testCaseId should return 4xx when mandatory header $businessHeaderName is missing',
    async ({ headerKey }) => {
      const response = await ingestDocumentsWithHeaderOverrides(
        [riai698Config.singleFileCases[2].fileName],
        {
          batchMode: false,
          omitHeaders: [headerKey],
        }
      );

      expect(response.status).toBeGreaterThanOrEqual(400);
      expect(response.status).toBeLessThan(500);

      if (response.data && typeof response.data === 'object') {
        const responseBody = response.data as Record<string, unknown>;
        const errorSignal =
          responseBody.detail ||
          responseBody.message ||
          responseBody.error ||
          responseBody.error_message;
        expect(errorSignal).toBeDefined();
      }
    },
    120000
  );
});
