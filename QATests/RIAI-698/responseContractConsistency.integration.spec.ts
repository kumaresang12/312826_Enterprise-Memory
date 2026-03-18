import { riai698Config } from '../config/test.config';

import { assertResponseContractConsistency, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Response Contract Consistency Integration Tests
 * Security: Validates stable response schema for successful single and batch ingestion flows.
 * Green Software: Uses one single-file and one batch request with centralized assertion helper.
 */
describe('RIAI-698 - Response Contract Consistency', () => {
  /**
   * Scenario 10
   * Given a successful ingestion request
   * When the response is returned
   * Then the response includes ingestion status
   * And ingestion_id (single or list)
   * And relevant batch metadata for batch mode
   */
  it('TC_69810_001 should return consistent contract for successful single-file ingestion', async () => {
    const response = await ingestDocuments([riai698Config.singleFileCases[2].fileName], {
      batchMode: false,
    });

    assertResponseContractConsistency(response, { batchMode: false });
  }, 120000);

  it('TC_69810_002 should return consistent contract for successful batch ingestion', async () => {
    const response = await ingestDocuments(riai698Config.batchScenarioFiles, {
      batchMode: true,
    });

    assertResponseContractConsistency(response, { batchMode: true });
  }, 240000);
});
