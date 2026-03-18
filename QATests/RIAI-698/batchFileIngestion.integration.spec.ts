import { riai698Config } from '../config/test.config';

import { assertBatchFileContract, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Batch File Ingestion Integration Tests
 * Security: Validates independent ingestion identifiers and statuses per file in a batch request.
 * Green Software: Reuses centralized helper/config to avoid duplicated setup across tests.
 */
describe('RIAI-698 - Batch File Ingestion', () => {
  /**
   * Scenario 2
   * Given a request with multiple document files
   * When the ingestion API is called with batch mode enabled
   * Then the system ingests each file independently
   * And returns a list of ingestion_ids with individual ingestion statuses
   */
  it('TC_69802_001 should ingest files independently in batch mode and return ingestion_id list with statuses', async () => {
    const filesToIngest = riai698Config.batchScenarioFiles;
    const response = await ingestDocuments(filesToIngest, { batchMode: true });

    assertBatchFileContract(response, filesToIngest.length);
  }, 240000);
});
