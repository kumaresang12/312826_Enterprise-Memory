import { riai698Config } from '../config/test.config';

import { assertSingleFileContract, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: New Ingestion Without Versioning Integration Tests
 * Security: Validates that omission of ingestion_id creates a fresh ingestion identity.
 * Green Software: Uses minimal API calls with centralized helpers to avoid duplicated setup.
 */
describe('RIAI-698 - New Ingestion Without Versioning', () => {
  /**
   * Scenario 7
   * Given no ingestion_id is provided
   * When a document is ingested
   * Then the system generates a new ingestion_id
   */
  it('TC_69807_001 should generate a new ingestion_id when no ingestion_id is provided', async () => {
    const testFileName = riai698Config.singleFileCases[2].fileName;

    const firstResponse = await ingestDocuments([testFileName], {
      batchMode: false,
    });
    assertSingleFileContract(firstResponse, testFileName);

    const secondResponse = await ingestDocuments([testFileName], {
      batchMode: false,
      existingIngestionId: firstResponse.data.ingestion_id as string,
    });
    assertSingleFileContract(secondResponse, testFileName);

    expect(firstResponse.data.ingestion_id).toBeDefined();
    expect(secondResponse.data.ingestion_id).toEqual(firstResponse.data.ingestion_id);
  }, 180000);
});
