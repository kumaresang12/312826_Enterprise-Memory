import { riai698Config } from '../config/test.config';

import {
  assertSingleFileContract,
  getIngestionById,
  getIngestionVersion,
  ingestDocuments,
} from './riai698.shared';

/**
 * RIAI-698: Backward Compatibility Integration Tests
 * Security: Ensures legacy ingestion records remain consistent when new requests are processed.
 * Green Software: Uses minimal create-and-verify flow to avoid unnecessary repeated ingestion operations.
 */
describe('RIAI-698 - Backward Compatibility', () => {
  /**
   * Scenario 13
   * Given documents ingested through earlier API versions
   * When new ingestion requests are processed
   * Then existing ingestion workflows remain unaffected
   */
  it('TC_69813_001 should keep legacy ingestion workflow unaffected after new requests', async () => {
    const legacyFile = riai698Config.backwardCompatibilityFiles.legacyFile;
    const newFile = riai698Config.backwardCompatibilityFiles.newFile;

    const legacyIngestionResponse = await ingestDocuments([legacyFile], { batchMode: false });
    assertSingleFileContract(legacyIngestionResponse, legacyFile);

    const legacyIngestionId = legacyIngestionResponse.data.ingestion_id as string;
    const legacyVersionAtCreate = getIngestionVersion(legacyIngestionResponse);

    const newIngestionResponse = await ingestDocuments([newFile], { batchMode: false });
    assertSingleFileContract(newIngestionResponse, newFile);

    expect(newIngestionResponse.data.ingestion_id).not.toBe(legacyIngestionId);

    const legacyLookupAfterNewRequest = await getIngestionById(legacyIngestionId, {
      tenantId: riai698Config.tenantId,
      classificationContext: riai698Config.classificationContext,
      language: riai698Config.language,
    });

    expect(legacyLookupAfterNewRequest.status).toBe(200);
    expect(legacyLookupAfterNewRequest.data.ingestion_id).toBe(legacyIngestionId);
    expect(typeof legacyLookupAfterNewRequest.data.status).toBe('string');
    expect((legacyLookupAfterNewRequest.data.status || '').length).toBeGreaterThan(0);

    const legacyVersionAfterNewRequest = getIngestionVersion(legacyLookupAfterNewRequest);
    if (
      typeof legacyVersionAtCreate === 'number' &&
      typeof legacyVersionAfterNewRequest === 'number'
    ) {
      expect(legacyVersionAfterNewRequest).toBeGreaterThanOrEqual(legacyVersionAtCreate);
    }
  }, 240000);
});
