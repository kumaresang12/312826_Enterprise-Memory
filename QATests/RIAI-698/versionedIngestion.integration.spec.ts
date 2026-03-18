import { riai698Config } from '../config/test.config';

import { assertSingleFileContract, getIngestionVersion, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Versioned Ingestion Integration Tests
 * Security: Verifies amendment requests remain linked to existing ingestion identity.
 * Green Software: Uses two focused ingestion operations with shared helper logic.
 */
describe('RIAI-698 - Versioned Ingestion', () => {
  /**
   * Scenario 6
   * Given an existing ingestion_id is provided in the request
   * When a new document is ingested
   * Then the system creates a new version of the document
   * And links it to the existing ingestion_id
   */
  it('TC_69806_001 should create a new version linked to provided ingestion_id', async () => {
    const baseFile = riai698Config.versionedIngestionFiles.baseFile;
    const amendedFile = riai698Config.versionedIngestionFiles.amendedFile;

    const initialResponse = await ingestDocuments([baseFile], { batchMode: false });
    assertSingleFileContract(initialResponse, baseFile);

    expect(initialResponse.data.ingestion_id).toBeDefined();
    const existingIngestionId = initialResponse.data.ingestion_id as string;
    const initialVersion = getIngestionVersion(initialResponse);

    const amendmentResponse = await ingestDocuments([amendedFile], {
      batchMode: false,
      existingIngestionId,
    });

    expect(riai698Config.successHttpCodes).toContain(amendmentResponse.status as 200 | 202);
    expect(amendmentResponse.data.ingestion_id).toBe(existingIngestionId);
    expect(amendmentResponse.data.status).toBeDefined();
    expect(riai698Config.allowedStatuses).toContain(
      (amendmentResponse.data.status || '').toUpperCase() as
        | 'SUCCESS'
        | 'COMPLETED'
        | 'PROCESSING'
        | 'PENDING'
    );

    const amendmentVersion = getIngestionVersion(amendmentResponse);
    if (typeof initialVersion === 'number' && typeof amendmentVersion === 'number') {
      expect(amendmentVersion).toBeGreaterThanOrEqual(initialVersion + 1);
    }
  }, 180000);
});
